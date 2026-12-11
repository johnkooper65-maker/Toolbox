"""Updates from GitHub Releases: check for a newer version, download the installer, run it.

How it works: you publish `Toolbox Setup.exe` as a release asset on your GitHub repository (tag = version,
e.g. v12.1; see publish_release.bat). Installed copies compare that tag with their own version number.
A release can also carry a small update file ("Toolbox Update from 33.2.exe") that only holds the files that changed
since that version; an installed copy of exactly that version downloads it instead of the full installer.
"""
import hashlib
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox, ttk

from toolbox_app.core import lazy_import
requests = lazy_import("requests", required=True)      # loaded the first time it is used, not while Toolbox starts

from toolbox_app.about import UPDATE_REPO, VERSION
from toolbox_app.core import load_config, save_config

API = "https://api.github.com"
STATE_KEY = "updates"                     # {"skip": "v12.2", "installed": "v12.1"}
IS_WIN = sys.platform.startswith("win")
DETACHED = 0x00000008 if IS_WIN else 0
NO_WINDOW = 0x08000000 if IS_WIN else 0
results = queue.Queue()                   # (manual, UpdateInfo | None, error text | None)


class UpdateError(Exception):
    pass


class UpdateInfo:
    def __init__(self, tag, notes, page, asset_name, asset_url, size, sha256, small=False, full=None, check_url=""):
        self.tag, self.notes, self.page = tag, notes or "", page
        self.asset_name, self.asset_url, self.size, self.sha256 = asset_name, asset_url, size, sha256
        self.version = tag.lstrip("vV")
        self.small = small                  # True: this is the small update file made for the installed version
        self.full = full                    # the same release's full installer, to fall back on (an UpdateInfo)
        self.check_url = check_url          # the small file's list of files (a .json next to it): lets us check it fits


def parse_version(text):
    m = re.match(r"\s*[vV]?(\d+(?:\.\d+)*)", str(text or ""))
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def is_newer(a, b):
    """True if version a is newer than version b (12.1 vs 12.1.0 count as equal)."""
    x, y = list(parse_version(a)), list(parse_version(b))
    n = max(len(x), len(y))
    return (x + [0] * (n - len(x))) > (y + [0] * (n - len(y))) if x else False


def state():
    s = load_config().get(STATE_KEY)
    return s if isinstance(s, dict) else {}


def set_state(**kw):
    save_config({STATE_KEY: {**state(), **kw}})


def current_version():
    """The newer of our own version and the last one we installed (guards against update loops)."""
    inst = state().get("installed", "")
    return inst if is_newer(inst, VERSION) else VERSION


def configured():
    return bool(UPDATE_REPO and re.fullmatch(r"[\w.-]+/[\w.-]+", UPDATE_REPO))


def can_self_update():
    """Only copies installed with Toolbox Setup.exe can replace themselves."""
    return bool(getattr(sys, "frozen", False)) and (Path(sys.executable).resolve().parent / "install_manifest.txt").exists()


def check(repo=None, timeout=15):
    """The newest release if it is newer than this version, else None. Raises UpdateError."""
    repo = repo or UPDATE_REPO
    if not configured() and not repo:
        raise UpdateError("Updates aren't set up in this build.")
    try:
        r = requests.get(f"{API}/repos/{repo}/releases/latest", timeout=timeout,
                         headers={"Accept": "application/vnd.github+json", "User-Agent": "Toolbox-updater"})
    except requests.RequestException:
        raise UpdateError("Couldn't reach GitHub. Check your internet connection.") from None
    if r.status_code == 404:
        raise UpdateError("No release was found (it may not be published yet, or the repository is private).")
    if r.status_code in (403, 429):
        raise UpdateError("GitHub is limiting requests right now. Try again in a little while.")
    if r.status_code != 200:
        raise UpdateError(f"GitHub answered with an error ({r.status_code}).")
    data = r.json()
    tag = data.get("tag_name") or ""
    if not parse_version(tag) or not is_newer(tag, current_version()):
        return None
    return info_from_release(data, repo)


FROM_RE = re.compile(r"update\D*?from[ ._\-]*v?(\d+(?:\.\d+)*)", re.I)


def update_file_base(name):
    """The version an update file was made for ('Toolbox.Update.from.33.2.exe' -> '33.2'), or None for other files."""
    m = FROM_RE.search(str(name or ""))
    return m.group(1) if m else None


def _asset_info(data, repo, a):
    sha = str(a.get("digest", "")) [7:].lower() if str(a.get("digest", "")).startswith("sha256:") else ""
    return UpdateInfo(data.get("tag_name") or "", data.get("body"),
                      data.get("html_url") or f"https://github.com/{repo}/releases",
                      a["name"], a.get("browser_download_url") or "", a.get("size", 0), sha)


def info_from_release(data, repo=None, current=None):
    """An UpdateInfo from one GitHub release. Its full installer is the .exe asset with 'setup' in its name. When the
    release also has a small update file made for the version that is installed now (`current`), that one is used and
    the full installer is kept as `full`, the fallback."""
    repo = repo or UPDATE_REPO
    current = VERSION if current is None else current
    assets = [a for a in data.get("assets", []) if str(a.get("name", "")).lower().endswith(".exe")]
    updates = [a for a in assets if update_file_base(a["name"]) is not None]
    others = [a for a in assets if a not in updates]
    best = next((a for a in others if "setup" in a["name"].lower()), others[0] if others else None)
    if best is None:
        return UpdateInfo(data.get("tag_name") or "", data.get("body"),
                          data.get("html_url") or f"https://github.com/{repo}/releases", "", "", 0, "")
    info = _asset_info(data, repo, best)
    small = next((a for a in updates if parse_version(update_file_base(a["name"])) and
                  not is_newer(update_file_base(a["name"]), current) and not is_newer(current, update_file_base(a["name"]))
                  and a.get("size", 0) < best.get("size", 0)), None)
    if small is not None:
        chosen = _asset_info(data, repo, small)
        chosen.small, chosen.full = True, info
        stem = small["name"].rsplit(".", 1)[0].lower()
        side = next((a for a in data.get("assets", []) if str(a.get("name", "")).lower() == stem + ".json"), None)
        chosen.check_url = (side or {}).get("browser_download_url") or ""
        return chosen
    return info


def _get_json(url, timeout=15):
    try:
        r = requests.get(url, timeout=timeout,
                         headers={"Accept": "application/vnd.github+json", "User-Agent": "Toolbox-updater"})
    except requests.RequestException:
        raise UpdateError("Couldn't reach GitHub. Check your internet connection.") from None
    if r.status_code == 404:
        raise UpdateError("That release was not found on GitHub.")
    if r.status_code in (403, 429):
        raise UpdateError("GitHub is limiting requests right now. Try again in a little while.")
    if r.status_code != 200:
        raise UpdateError(f"GitHub answered with an error ({r.status_code}).")
    return r.json()


def release_for(version, repo=None):
    """The release published for exactly this version (to put the same version back: Repair), or an UpdateError."""
    repo = repo or UPDATE_REPO
    if not configured() and not repo:
        raise UpdateError("Updates aren't set up in this build.")
    info = info_from_release(_get_json(f"{API}/repos/{repo}/releases/tags/v{str(version).lstrip('vV')}"), repo)
    if not info.asset_url:
        raise UpdateError("That release has no installer to download.")
    return info


def previous_release(current=None, repo=None):
    """The newest published release that is older than `current` and has an installer (Update rollback)."""
    repo = repo or UPDATE_REPO
    if not configured() and not repo:
        raise UpdateError("Updates aren't set up in this build.")
    current = current or VERSION
    best = None
    for data in _get_json(f"{API}/repos/{repo}/releases?per_page=30"):
        tag = data.get("tag_name") or ""
        if data.get("draft") or data.get("prerelease") or not parse_version(tag) or not is_newer(current, tag):
            continue
        info = info_from_release(data, repo)
        if info.asset_url and (best is None or is_newer(tag, best.tag)):
            best = info
    if best is None:
        raise UpdateError("There is no older version on GitHub to go back to.")
    return best


def check_async(manual):
    def work():
        try:
            results.put((manual, check(), None))
        except UpdateError as e:
            results.put((manual, None, str(e)))
        except Exception as e:                      # noqa: BLE001
            results.put((manual, None, f"Update check failed: {e}"))
    threading.Thread(target=work, daemon=True).start()


def installed_hashes_path():
    return Path(sys.executable).resolve().parent / "install_hashes.json"


def small_fits(info, hashes_path=None, get=None):
    """True when the small update file can be used on this copy: every file it does not carry must be installed exactly
    as it was when the update file was made. Anything unclear (no list, no network, unreadable) counts as 'no', and the
    full installer is used instead."""
    import json
    try:
        data = (get or _get_json)(info.check_url) if info.check_url else None
        if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
            return False
        mine = json.loads(Path(hashes_path or installed_hashes_path()).read_text(encoding="utf-8"))
        carried = set(data.get("carried") or [])
        return all(rel in carried or (mine.get(rel) or [None, None])[1] == sha
                   for rel, (_size, sha) in data["files"].items())
    except (UpdateError, OSError, ValueError, TypeError):
        return False


def _download_once(info, path, progress, cancelled):
    """One attempt. Raises UpdateError unless the *complete* file arrived intact."""
    digest = hashlib.sha256()
    done = 0
    try:
        with requests.get(info.asset_url, stream=True, timeout=(15, 30),
                          headers={"User-Agent": "Toolbox-updater", "Accept-Encoding": "identity"}) as r:
            r.raise_for_status()
            sent = int(r.headers.get("Content-Length") or 0)
            total = sent or info.size or 0
            with open(path, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    if cancelled():
                        raise UpdateError("cancelled")
                    f.write(chunk)
                    digest.update(chunk)
                    done += len(chunk)
                    progress(done, total)
                f.flush()
    except requests.RequestException as e:
        raise UpdateError(f"The download failed: {e}") from None
    except OSError as e:                                    # disk full, folder locked, ...
        raise UpdateError(f"Couldn't save the download: {e}") from None
    expected = sent or info.size or 0
    if expected and done != expected:                       # a cut-off download is what breaks the installer
        raise UpdateError(f"The download was cut off ({done / 1e6:.0f} of {expected / 1e6:.0f} MB).")
    with open(path, "rb") as f:
        if f.read(2) != b"MZ":
            raise UpdateError("The downloaded file isn't a program (GitHub may have sent an error page).")
    if info.sha256 and digest.hexdigest().lower() != info.sha256:
        raise UpdateError("The downloaded file doesn't match its checksum, so it was not installed.")


TEMP_PREFIXES = ("toolbox_update_", "toolbox_uninstall_")       # what the updater and the uninstaller leave in %TEMP%


def cleanup_temp(keep=(), temp=None):
    """Delete the installers the updater downloaded earlier (and the uninstaller's temporary copy). The installer
    is 100+ MB, and nothing ever removed it once it had run, so every update left one behind. A folder that is still
    in use (a running installer can't be deleted on Windows) is skipped and goes at the next start. `keep` are
    folders to leave alone. Returns (folders removed, bytes freed)."""
    import shutil
    root = Path(temp or tempfile.gettempdir())
    keep = {str(Path(k).resolve()) for k in keep}
    removed = freed = 0
    try:
        folders = [p for p in root.iterdir() if p.is_dir() and p.name.startswith(TEMP_PREFIXES)]
    except OSError:
        return 0, 0
    for folder in folders:
        if str(folder.resolve()) in keep:
            continue
        size = 0
        for f in folder.rglob("*"):
            try:
                size += f.stat().st_size if f.is_file() else 0
            except OSError:
                pass
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            removed += 1
            freed += size
    return removed, freed


def download(info, progress, cancelled, full_only=False):
    """Download the installer to a fresh temp folder, retrying a broken download, and verify it is
    complete (size, program header, checksum). Returns the path. A download that fails or is cancelled
    leaves nothing behind. A small update file that cannot be downloaded is replaced by the full installer.
    `full_only` skips the small update file and takes the full installer of the newest version."""
    import shutil
    folder = Path(tempfile.mkdtemp(prefix="toolbox_update_"))
    path = folder / "Toolbox Setup.exe"
    last = None
    try:
        small, full = getattr(info, "small", False), getattr(info, "full", None)
        use_small = bool(small and full) and not full_only and small_fits(info)
        for attempt_info in ([info, full] if use_small else [full] if small and full else [info]):
            for attempt in range(3):
                try:
                    _download_once(attempt_info, path, progress, cancelled)
                    return path
                except UpdateError as e:
                    last = e
                    path.unlink(missing_ok=True)
                    if str(e) == "cancelled" or cancelled():
                        raise UpdateError("cancelled") from None
                    time.sleep(0.5 * (attempt + 1))
        raise UpdateError(f"{last}\nTried 3 times. Check your connection (or free disk space) and try again.")
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def _clean_env():
    """The environment for the installer. A program built with PyInstaller (like this one) leaves
    markers in its environment; a second PyInstaller program started from it would otherwise think it
    belongs to us and fail to unpack ('couldn't extract payload.zip')."""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("_PYI") and k.upper() not in ("_MEIPASS2", "PYINSTALLER_RESET_ENVIRONMENT")}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def launch_installer(path):
    path = Path(path)
    if not path.is_file() or path.stat().st_size < 1_000_000:
        raise OSError("the downloaded installer is missing or incomplete")
    dest = Path(sys.executable).resolve().parent
    subprocess.Popen([str(path), "--update", str(dest)], creationflags=DETACHED | NO_WINDOW, close_fds=True,
                     env=_clean_env(), cwd=str(path.parent))    # not our own folder: it is about to be replaced


# ------------------------------------------------------------------ the window
class UpdateWindow:
    """'Update available' dialog (notes + buttons) and the download progress view."""

    def __init__(self, launcher, info, auto=False):
        self.app, self.info = launcher, info
        self.full_only = False                    # True: the person chose the full installer of the newest version
        self.q = queue.Queue()
        self.stop = threading.Event()
        self.busy = False
        root = launcher.root
        dlg = self.dlg = tk.Toplevel(root)
        dlg.title("Toolbox update")
        dlg.transient(root)
        dlg.resizable(False, False)
        dlg.protocol("WM_DELETE_WINDOW", self.later)
        self.body = tk.Frame(dlg)
        self.body.pack(padx=24, pady=18)
        if auto and can_self_update() and info.asset_url:
            self.begin()
        else:
            self.show_offer()
        self.place()
        self.poll()

    def place(self):
        self.app.apply_theme(self.dlg)
        self.dlg.update_idletasks()
        root = self.app.root
        try:
            x = root.winfo_rootx() + (root.winfo_width() - self.dlg.winfo_reqwidth()) // 2
            y = root.winfo_rooty() + max(10, (root.winfo_height() - self.dlg.winfo_reqheight()) // 3)
        except tk.TclError:
            x = y = 100
        self.dlg.geometry(f"+{max(x, 0)}+{max(y, 0)}")

    def clear(self):
        for w in self.body.winfo_children():
            w.destroy()

    def show_offer(self):
        self.clear()
        info, b = self.info, self.body
        tk.Label(b, text=f"Toolbox v{info.version} is available", font=("Segoe UI", 14, "bold"),
                 anchor="w").pack(fill="x")
        tk.Label(b, text=f"You have v{VERSION}.", fg="#666666", anchor="w").pack(fill="x", pady=(0, 8))
        if info.notes.strip():
            tk.Label(b, text="What's new:", anchor="w", font=("Segoe UI", 10, "bold")).pack(fill="x")
            box = tk.Text(b, width=62, height=min(12, max(3, info.notes.count("\n") + 2)), wrap="word",
                          font=("Segoe UI", 10))
            box.insert("1.0", info.notes.strip()[:2500])
            box.configure(state="disabled")
            box.pack(fill="x", pady=(2, 0))
        if info.small and info.full and can_self_update():
            tk.Label(b, text=f"Update now is the small update for v{VERSION} ({info.size / 1e6:.0f} MB, only what changed).",
                     fg="#666666", font=("Segoe UI", 9), anchor="w").pack(fill="x", pady=(10, 0))
            tk.Button(b, text=f"Download the full newest version instead ({info.full.size / 1e6:.0f} MB)", padx=8,
                      command=lambda: self.begin(full=True)).pack(anchor="w", pady=(4, 0))
            tk.Label(b, text="The full version is also the one to pick if the small update ever fails.",
                     fg="#666666", font=("Segoe UI", 9), anchor="w").pack(fill="x")
        row = tk.Frame(b)
        row.pack(fill="x", pady=(16, 0))
        if can_self_update() and info.asset_url:
            tk.Button(row, text="Update now", font=("Segoe UI", 10, "bold"), padx=14, command=self.begin).pack(side="right")
        else:
            tk.Button(row, text="Open download page", font=("Segoe UI", 10, "bold"), padx=14,
                      command=lambda: webbrowser.open(info.page)).pack(side="right")
        tk.Button(row, text="Later", padx=12, command=self.later).pack(side="right", padx=8)
        tk.Button(row, text="Skip this version", padx=8, command=self.skip).pack(side="left")
        if not can_self_update():
            tk.Label(b, text="This copy wasn't installed with Toolbox Setup, so it can't update itself.",
                     fg="#666666", font=("Segoe UI", 9), anchor="w").pack(fill="x", pady=(8, 0))
        self.place()

    def skip(self):
        set_state(skip=self.info.tag)
        self.dlg.destroy()

    def later(self):
        if self.busy:
            self.stop.set()                       # closing during the download = cancel
            return
        self.dlg.destroy()

    def begin(self, full=False):
        self.full_only = bool(full)
        self.clear()
        self.busy = True
        tk.Label(self.body, text=f"Downloading Toolbox v{self.info.version}" + (" (full version)" if full else "") + "...", font=("Segoe UI", 12, "bold"),
                 anchor="w").pack(fill="x")
        self.bar = ttk.Progressbar(self.body, length=380, maximum=100)
        self.bar.pack(fill="x", pady=(10, 6))
        self.status = tk.Label(self.body, text="Starting...", fg="#666666", anchor="w")
        self.status.pack(fill="x")
        tk.Button(self.body, text="Cancel", padx=12, command=self.stop.set).pack(anchor="e", pady=(12, 0))
        self.place()

        def work():
            try:
                path = download(self.info, lambda d, t: self.q.put(("progress", d, t)), self.stop.is_set,
                                full_only=self.full_only)
                try:                                 # keep the version we have now, so "Go back" has something to go back to
                    from toolbox_app import rollback
                    if rollback.enabled():
                        rollback.save_current()
                except Exception:                    # noqa: BLE001 - an update never fails because of this
                    pass
                self.q.put(("done", path))
            except UpdateError as e:
                self.q.put(("error", str(e)))
            except Exception as e:                  # noqa: BLE001
                self.q.put(("error", f"Something went wrong: {e}"))

        threading.Thread(target=work, daemon=True).start()

    def poll(self):
        if not self.dlg.winfo_exists():
            return
        try:
            while True:
                kind, *args = self.q.get_nowait()
                if kind == "progress":
                    done, total = args
                    if total:
                        self.bar["value"] = done / total * 100
                        self.status.configure(text=f"{done / 1e6:.0f} of {total / 1e6:.0f} MB")
                elif kind == "done":
                    self.finish(args[0])
                    return
                elif kind == "error":
                    self.busy = False
                    if args[0] != "cancelled":
                        messagebox.showerror("Toolbox update", args[0], parent=self.dlg)
                    self.show_offer()
        except queue.Empty:
            pass
        self.dlg.after(100, self.poll)

    def finish(self, path):
        set_state(installed=self.info.tag)
        try:
            launch_installer(path)
        except OSError as e:
            self.busy = False
            messagebox.showerror("Toolbox update", f"Couldn't start the installer: {e}", parent=self.dlg)
            self.show_offer()
            self.dlg.after(100, self.poll)
            return
        self.app.quit()
