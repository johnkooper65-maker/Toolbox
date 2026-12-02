"""Portable mode: Toolbox keeps its settings and data next to the program instead of in your user folder, so it can run
from a USB stick.

How it works
    * The switch is a small file, `toolbox_portable.flag`, in the folder of Toolbox.exe (when running from source: the
      folder with main.py). While it is there, Toolbox reads and writes `ToolboxData/` next to it:
          ToolboxData/config.json   the settings (what is normally ~/.toolbox_config.json)
          ToolboxData/data/         the data folder (what is normally ~/.toolbox_data)
    * Switching it ON COPIES your existing settings and data into ToolboxData. Nothing in your user folder is moved.
    * Switching it OFF compares ToolboxData with your user folder and copies back what changed in portable mode
      (new and newer files, changed settings). Nothing is deleted on either side.
    * Paths inside the settings that point into the data folder are rewritten when the data moves (and when the USB
      stick gets another drive letter on the next PC), so pictures and backgrounds are always found.

Your own data folder (33.0): Settings > Your data > "Data folder" can point Toolbox's settings and data at any folder you
pick (OneDrive, Dropbox, a USB stick). The choice is a small file in the user folder, `.toolbox_location.json`:
    {"folder": "D:\\Dropbox\\ToolboxData", "since": <time it was chosen>, "from": <where the data was before>}
    * The folder holds `config.json` and `data/`, like the portable folder. Choosing a folder COPIES the current settings and
      data there (nothing is moved or deleted); a folder that already holds Toolbox data (the second PC) can be used as
      it is, topped up with what it lacks, or filled from this PC.
    * Toolbox looks at the file once, at start-up. A folder that can't be reached (an unplugged stick) makes this run use
      the PC's own data, with a note, and the choice stays.
    * "Use the default folder again" copies back what changed and removes the file.
    * Portable mode (the switch next to Toolbox.exe) wins over it while it is on.

Nothing here touches the screen: the Settings page, core.py and the tests use these functions."""
import filecmp
import json
import os
import shutil
import sys
import time
from pathlib import Path

FLAG_NAME = "toolbox_portable.flag"
FOLDER = "ToolboxData"
STATE_NAME = "portable.json"            # inside the data folder: where the data was last seen (for the path rewrite)
ENV_BASE = "TOOLBOX_PORTABLE_DIR"       # lets tests (and people running from source) pick the folder
KEEP_HERE_SETTINGS = ("autostart", "icon_refreshed")     # belong to one installation, never copied between the two
KEEP_HERE_KEYS = ("killswitch", "updates")               # start-up / update bookkeeping of one installation
MAX_JSON_BYTES = 8 * 1024 ** 2
SAME_TIME = 2.0                                          # seconds: file times closer than this count as equal


class PortableError(Exception):
    """A problem that is worth showing to the person as it is written."""


# ------------------------------------------------------------------ where things are
def app_dir():
    """The folder next to the program: the .exe's folder, or the folder with main.py when running from source."""
    env = os.environ.get(ENV_BASE)
    if env:
        return Path(env)
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def flag_path(base=None):
    return Path(base or app_dir()) / FLAG_NAME


def flag_on(base=None):
    return flag_path(base).is_file()


def read_flag(base=None):
    try:
        data = json.loads(flag_path(base).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def portable_paths(base=None):
    """(data folder, settings file) used in portable mode."""
    root = Path(base or app_dir()) / FOLDER
    return root / "data", root / "config.json"


LOCATION_NAME = ".toolbox_location.json"   # in the user folder: the data folder the person picked (see the top of this file)
DATA_SUBFOLDER = "ToolboxData"             # made inside a picked folder that is not a Toolbox data folder already
_STARTED = time.time()                     # when this run began (the last-changes copy at the end only covers this run)
# Left out when the data goes to another folder: things that belong to this PC (the old program versions kept for
# "go back", the browser profile of the SpicyChat tool, which Windows ties to this account, and the malware Quarantine
# - never into a cloud folder) ...
NEVER_COPY = ("rollback", "spicychat_web", "quarantine", "error.log")
# ... and the big downloads that Toolbox fetches again when a tool needs them (voice engine, upscaler models, the mod
# manager's cache). They are only copied when the person asks for it.
HEAVY = ("engines", "rvc", "modmanager")


def default_paths(home=None):
    """(data folder, settings file) in the user folder: where Toolbox keeps things unless another folder was picked."""
    home = Path(home) if home else Path.home()
    return home / ".toolbox_data", home / ".toolbox_config.json"


def location_file(home=None):
    return (Path(home) if home else Path.home()) / LOCATION_NAME


def read_location(home=None):
    """The saved choice of data folder: {"folder", "since", "from"} (empty when none was picked or the file is bad)."""
    try:
        data = json.loads(location_file(home).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict) or not isinstance(data.get("folder"), str) or not data["folder"].strip():
        return {}
    return data


def custom_root(home=None):
    """The folder picked as the place for the data, or None."""
    folder = read_location(home).get("folder")
    return Path(folder) if folder else None


def custom_paths(root):
    """(data folder, settings file) inside a picked folder."""
    root = Path(root)
    return root / "data", root / "config.json"


def regular_paths(home=None):
    """(data folder, settings file) used when portable mode is off: the picked folder, else the user folder."""
    root = custom_root(home)
    return custom_paths(root) if root is not None else default_paths(home)


def writable(folder):
    """True when files can be made in `folder` (a USB stick that is locked, or Program Files, say, says no)."""
    try:
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / (".write_test_%d" % os.getpid())
        probe.write_text("x", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


class Location:
    """Where this run keeps its settings and data."""

    def __init__(self, data_dir, config_path, portable, note=""):
        self.data_dir, self.config_path, self.portable, self.note = Path(data_dir), Path(config_path), portable, note


def _usable_root(root):
    return root.is_dir() and writable(root)


def _regular_location(home=None):
    """Where a run without portable mode keeps things, and a note when the picked folder could not be used."""
    root = custom_root(home)
    if root is None:
        data, cfg = default_paths(home)
        return data, cfg, False, ""
    if _usable_root(root):
        data, cfg = custom_paths(root)
        try:
            data.mkdir(parents=True, exist_ok=True)
            _follow_the_move(data, cfg)
        except OSError:
            pass
        return data, cfg, True, ""
    data, cfg = default_paths(home)
    return data, cfg, False, (f"The data folder you picked ({root}) can't be reached (a USB stick that is not plugged "
                              "in, or a folder that was moved?), so this PC's own settings are used for now.")


def resolve(base=None, home=None):
    """Decide at start-up (core.py calls this once): portable folder when the switch is on and the place can be written
    to, otherwise the folder picked in Settings, otherwise the user folder."""
    data, cfg, _custom, note = _regular_location(home)
    if not flag_on(base):
        return Location(data, cfg, False, note)
    pdata, pcfg = portable_paths(base)
    if not writable(pdata.parent):
        return Location(data, cfg, False, "Portable mode is on, but Toolbox can't write next to itself here, so the "
                                          "settings of this PC are used.")
    try:
        pdata.mkdir(parents=True, exist_ok=True)
        _follow_the_move(pdata, pcfg)
    except OSError:
        pass
    return Location(pdata, pcfg, True)


# ------------------------------------------------------------------ rewriting paths that point into the data folder
def _norm(path):
    return str(path).replace("/", "\\").rstrip("\\").lower()


def rebase_value(value, old, new):
    """`value` with every text that starts with the folder `old` changed to start with `new` (lists and dicts too)."""
    if isinstance(value, str):
        o = _norm(old)
        if not o:
            return value
        s = value.replace("/", "\\")
        low = s.lower()
        if low == o or low.startswith(o + "\\"):
            tail = s[len(o):]
            sep = "/" if "/" in str(new) and "\\" not in str(new) else "\\"
            return str(new).rstrip("\\/") + tail.replace("\\", sep)
        return value
    if isinstance(value, list):
        return [rebase_value(v, old, new) for v in value]
    if isinstance(value, dict):
        return {rebase_value(k, old, new) if isinstance(k, str) else k: rebase_value(v, old, new)
                for k, v in value.items()}
    return value


def _load_json(path):
    try:
        if path.stat().st_size > MAX_JSON_BYTES:
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def rebase_files(folder, old, new):
    """Rewrite the paths in every small .json file under `folder` (the data folder just moved)."""
    changed = 0
    if _norm(old) == _norm(new):
        return 0
    for p in Path(folder).rglob("*.json"):
        if p.name == STATE_NAME:
            continue
        data = _load_json(p)
        if data is None:
            continue
        fresh = rebase_value(data, old, new)
        if fresh != data:
            stamp = p.stat().st_mtime
            _write_json(p, fresh)
            os.utime(p, (stamp, stamp))
            changed += 1
    return changed


def _follow_the_move(pdata, pcfg):
    """Portable data that was last used on another drive letter / folder: point its paths at where it is now."""
    state_file = pdata / STATE_NAME
    state = _load_json(state_file) or {}
    old = state.get("data_dir")
    if old and _norm(old) != _norm(pdata):
        cfg = _load_json(pcfg)
        if isinstance(cfg, dict):
            stamp = pcfg.stat().st_mtime
            _write_json(pcfg, rebase_value(cfg, old, pdata))
            os.utime(pcfg, (stamp, stamp))
        rebase_files(pdata, old, pdata)
    if _norm(state.get("data_dir", "")) != _norm(pdata):
        _write_json(state_file, {"data_dir": str(pdata)})


# ------------------------------------------------------------------ copying
class Report:
    """What a copy did, in numbers (for the message the person reads)."""

    def __init__(self):
        self.files = 0          # files copied (new or changed)
        self.settings = 0       # settings entries copied
        self.kept = 0           # files that were different but newer on the other side: left alone

    def __bool__(self):
        return bool(self.files or self.settings)

    def text(self, verb="Copied"):
        if not self:
            return "Everything was already the same."
        parts = []
        if self.files:
            parts.append(f"{self.files} file{'s' if self.files != 1 else ''}")
        if self.settings:
            parts.append(f"{self.settings} setting{'s' if self.settings != 1 else ''}")
        return f"{verb} " + " and ".join(parts) + "."


def _same_content(a, b, old, new):
    """True when file `a` (after its paths are rewritten from `old` to `new`) says what file `b` says."""
    try:
        if a.suffix.lower() == ".json":
            da = _load_json(a)
            if da is not None:
                return rebase_value(da, old, new) == _load_json(b)
        return a.stat().st_size == b.stat().st_size and filecmp.cmp(a, b, shallow=False)
    except OSError:
        return False


def _copy_one(src, dst, old, new):
    dst.parent.mkdir(parents=True, exist_ok=True)
    data = _load_json(src) if src.suffix.lower() == ".json" else None
    if data is not None:
        _write_json(dst, rebase_value(data, old, new))
        st = src.stat()
        os.utime(dst, (st.st_atime, st.st_mtime))
    else:
        shutil.copy2(src, dst)


def _walk_files(src_dir, skip=()):
    """Every file under `src_dir` (sorted), without the top-level folders or files named in `skip`."""
    skip = {str(n).lower() for n in skip}
    out = []
    src_dir = Path(src_dir)
    for dirpath, dirnames, filenames in os.walk(src_dir):
        here = Path(dirpath)
        if here == src_dir and skip:
            dirnames[:] = [d for d in dirnames if d.lower() not in skip]
            filenames = [f for f in filenames if f.lower() not in skip]
        dirnames.sort()
        out.extend(here / f for f in sorted(filenames))
    return sorted(out)


def copy_files(src_dir, dst_dir, old, new, only_missing=False, newer_than=None, margin=SAME_TIME, skip=()):
    """Copy files of `src_dir` to `dst_dir`: the ones that are missing there, and (unless only_missing) the ones that
    differ and are newer here. `newer_than` limits it to files changed after that moment. `skip` names top-level
    folders that are left out. Never deletes."""
    rep = Report()
    src_dir, dst_dir = Path(src_dir), Path(dst_dir)
    if not src_dir.is_dir():
        return rep
    for src in _walk_files(src_dir, skip):
        try:
            if not src.is_file() or src.name in (STATE_NAME,) or src.name.startswith(".write_test_"):
                continue
            if newer_than is not None and src.stat().st_mtime <= newer_than:
                continue
            dst = dst_dir / src.relative_to(src_dir)
            if not dst.exists():
                _copy_one(src, dst, old, new)
                rep.files += 1
            elif only_missing:
                continue
            elif _same_content(src, dst, old, new):
                continue
            elif src.stat().st_mtime > dst.stat().st_mtime + margin:
                _copy_one(src, dst, old, new)
                rep.files += 1
            else:
                rep.kept += 1
        except OSError:
            continue
    return rep


def copy_settings(src_cfg, dst_cfg, old, new, only_missing=False, margin=SAME_TIME):
    """Bring the settings of `src_cfg` over to `dst_cfg` (top-level entries; the 'settings' entry one by one).
    Entries that belong to one installation stay where they are. Returns how many entries changed."""
    src = _load_json(Path(src_cfg))
    if not isinstance(src, dict):
        return 0
    dst = _load_json(Path(dst_cfg))
    fresh = not isinstance(dst, dict)
    if fresh:
        dst = {}
    src = rebase_value(src, old, new)
    newer = fresh or Path(src_cfg).stat().st_mtime > Path(dst_cfg).stat().st_mtime + margin
    changed = 0
    for key, value in src.items():
        if key in KEEP_HERE_KEYS and key in dst and not fresh:
            continue
        if key not in dst:
            dst[key] = value
            changed += 1
        elif only_missing or not newer or dst[key] == value:
            continue
        elif key == "settings" and isinstance(value, dict) and isinstance(dst[key], dict):
            for k, v in value.items():
                if k in KEEP_HERE_SETTINGS and k in dst[key]:
                    continue
                if dst[key].get(k, object()) != v:
                    dst[key][k] = v
                    changed += 1
        else:
            dst[key] = value
            changed += 1
    if changed:
        _write_json(Path(dst_cfg), dst)
    return changed


# ------------------------------------------------------------------ the two switches
def enable(base=None, home=None, clock=time.time):
    """Switch portable mode on: copy this PC's settings and data next to Toolbox (what is already there stays), then
    set the switch. Returns a Report. Raises PortableError when Toolbox can't write next to itself."""
    base = Path(base or app_dir())
    pdata, pcfg = portable_paths(base)
    rdata, rcfg = regular_paths(home)
    if not writable(pdata.parent):
        raise PortableError("Toolbox can't save files in its own folder here, so it can't be portable. Move Toolbox to "
                            "a USB stick or a folder you may write to (not Program Files) and try again.")
    pdata.mkdir(parents=True, exist_ok=True)
    rep = copy_files(rdata, pdata, rdata, pdata, only_missing=True)
    rep.settings = copy_settings(rcfg, pcfg, rdata, pdata, only_missing=True)
    _write_json(pdata / STATE_NAME, {"data_dir": str(pdata)})
    _write_json(flag_path(base), {"since": clock(), "from": str(rdata)})
    return rep


def disable(base=None, home=None):
    """Switch portable mode off: what changed in the portable copy is copied back into this PC's settings and data
    (new files, newer files, changed settings), then the switch is removed. The portable folder itself stays, so
    the USB stick still has its data. Returns a Report."""
    base = Path(base or app_dir())
    pdata, pcfg = portable_paths(base)
    rdata, rcfg = regular_paths(home)
    rep = sync_back(pdata, pcfg, rdata, rcfg)
    try:
        flag_path(base).unlink()
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise PortableError(f"The portable switch could not be turned off: {exc}") from None
    return rep


def sync_back(pdata, pcfg, rdata, rcfg, skip=()):
    """Portable -> this PC: the files and settings that changed in portable mode."""
    pdata, rdata = Path(pdata), Path(rdata)
    rep = copy_files(pdata, rdata, pdata, rdata, skip=skip)
    rep.settings = copy_settings(pcfg, rcfg, pdata, rdata)
    return rep


def sync_forward(rdata, rcfg, pdata, pcfg, since, skip=()):
    """This PC -> portable: only what changed after the switch was turned on while Toolbox was already running."""
    rdata, pdata = Path(rdata), Path(pdata)
    rep = copy_files(rdata, pdata, rdata, pdata, newer_than=since, margin=0, skip=skip)
    try:
        if Path(rcfg).stat().st_mtime > since:
            rep.settings = copy_settings(rcfg, pcfg, rdata, pdata, margin=0)
    except OSError:
        pass
    return rep


def finish(running_portable, data_dir, config_path, base=None, home=None):
    """When Toolbox closes: the switch may have been changed during this run, so this run kept writing to the old
    place. Bring those last changes over. Returns a Report, or None when there is nothing to do."""
    on = flag_on(base)
    rdata, rcfg = regular_paths(home)
    pdata, pcfg = portable_paths(base)
    if not running_portable and not on:
        return _finish_folder_change(data_dir, config_path, home)
    if running_portable and not on:
        return sync_back(data_dir, config_path, rdata, rcfg)
    if not running_portable and on:
        since = read_flag(base).get("since")
        if not isinstance(since, (int, float)):
            return None
        return sync_forward(data_dir, config_path, pdata, pcfg, since)
    return None


# ------------------------------------------------------------------ the data folder picked in Settings
def _has_data(root):
    """True when `root` already holds Toolbox data (a settings file, or anything in its data folder)."""
    data, cfg = custom_paths(root)
    try:
        return cfg.is_file() or (data.is_dir() and any(data.iterdir()))
    except OSError:
        return False


def folder_for(picked):
    """The folder Toolbox would really use for a picked one: the picked folder itself when it is a Toolbox data
    folder already (or is called ToolboxData), else a ToolboxData folder inside it."""
    picked = Path(picked)
    if picked.name.lower() == DATA_SUBFOLDER.lower() or _has_data(picked):
        return picked
    return picked / DATA_SUBFOLDER


def _inside(child, parent):
    try:
        child, parent = Path(os.path.abspath(child)), Path(os.path.abspath(parent))
    except (OSError, ValueError):
        return False
    return parent == child or parent in child.parents


def folder_state(picked, home=None):
    """What choosing `picked` would mean: {"root", "has_data", "same", "error"}. `error` is text for the person, or ''."""
    out = {"root": None, "has_data": False, "same": False, "error": ""}
    picked = Path(picked) if picked else None
    if picked is None or not str(picked).strip():
        out["error"] = "No folder was picked."
        return out
    if not picked.is_dir():
        out["error"] = "That folder does not exist."
        return out
    root = folder_for(picked)
    out["root"] = root
    cur_data, _cfg = regular_paths(home)
    if _norm(custom_paths(root)[0]) == _norm(cur_data):
        out["same"] = True
        return out
    if _inside(root, cur_data) or _inside(cur_data, root):
        out["error"] = "Pick a folder outside the one Toolbox keeps its data in now."
        return out
    if not writable(root if root.exists() else root.parent):
        out["error"] = "Toolbox can't save files in that folder (is it locked, or a drive that is read-only?)."
        return out
    out["has_data"] = _has_data(root)
    return out


def estimate(with_heavy=False, home=None):
    """(files, bytes) a change of folder would copy from the current data folder."""
    data, _cfg = regular_paths(home)
    skip = NEVER_COPY + (() if with_heavy else HEAVY)
    files = size = 0
    for p in _walk_files(data, skip):
        try:
            if p.is_file() and p.name != STATE_NAME:
                files += 1
                size += p.stat().st_size
        except OSError:
            continue
    return files, size


def heavy_present(home=None):
    """Names of the big downloads (HEAVY) that exist in the current data folder, with their sizes: [(name, bytes)]."""
    data, _cfg = regular_paths(home)
    out = []
    for name in HEAVY:
        folder = data / name
        if not folder.is_dir():
            continue
        size = 0
        for p in _walk_files(folder):
            try:
                size += p.stat().st_size
            except OSError:
                pass
        out.append((name, size))
    return out


def change_folder(picked, mode="copy", home=None, clock=time.time, with_heavy=False):
    """Make `picked` the place for Toolbox's settings and data from the next start. The current settings and data are
    copied there first; nothing is moved or deleted. When the folder already holds Toolbox data, `mode` says what
    happens: "copy" (this PC's newer files and settings go there, the rest of it stays), "merge" (only what is missing
    there is added) or "use" (nothing is copied; the folder is used as it is). Things that belong to this PC (NEVER_COPY)
    are never copied, and the big downloads (HEAVY) only with `with_heavy`. Returns a Report."""
    if mode not in ("copy", "merge", "use"):
        raise PortableError("Unknown way of choosing the folder.")
    state = folder_state(picked, home)
    if state["error"]:
        raise PortableError(state["error"])
    if state["same"]:
        raise PortableError("Toolbox already keeps its data in that folder.")
    root = state["root"]
    ndata, ncfg = custom_paths(root)
    odata, ocfg = regular_paths(home)
    rep = Report()
    fresh_state = not (ndata / STATE_NAME).is_file()
    try:
        ndata.mkdir(parents=True, exist_ok=True)
        if mode != "use":
            only_missing = mode == "merge"
            skip = NEVER_COPY + (() if with_heavy else HEAVY)
            rep = copy_files(odata, ndata, odata, ndata, only_missing=only_missing, skip=skip)
            rep.settings = copy_settings(ocfg, ncfg, odata, ndata, only_missing=only_missing)
        if fresh_state:
            _write_json(ndata / STATE_NAME, {"data_dir": str(ndata)})
        _write_json(location_file(home), {"folder": str(root), "since": clock(), "from": str(odata)})
    except OSError as exc:
        raise PortableError(f"Toolbox could not copy your data there: {exc}") from None
    return rep


def reset_folder(home=None):
    """Go back to the user folder: what changed in the picked folder is copied back, then the choice is forgotten.
    Returns a Report."""
    root = custom_root(home)
    if root is None:
        raise PortableError("Toolbox already keeps its data in your user folder.")
    cdata, ccfg = custom_paths(root)
    ddata, dcfg = default_paths(home)
    rep = Report()
    try:
        ddata.mkdir(parents=True, exist_ok=True)
        if cdata.is_dir():
            rep = sync_back(cdata, ccfg, ddata, dcfg, skip=NEVER_COPY + HEAVY)
        location_file(home).unlink()
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise PortableError(f"Toolbox could not go back to your user folder: {exc}") from None
    return rep


def _finish_folder_change(data_dir, config_path, home=None):
    """The place for the data was changed while this run was going (a folder picked, another one picked, or the user
    folder chosen again): this run kept writing to the old place. Copy what changed since to the new one. A run that
    already uses the right place has nothing to do."""
    want_data, want_cfg = regular_paths(home)
    if _norm(want_data) == _norm(data_dir):
        return None
    loc = read_location(home)
    since = loc.get("since") if loc else None
    if loc and isinstance(since, (int, float)) and since >= _STARTED - 1:
        threshold = since                           # picked during this run
    elif not loc and _norm(data_dir) != _norm(default_paths(home)[0]):
        threshold = _STARTED - 1                    # the choice was removed during this run: everything it changed
    else:
        return None                                 # (a picked folder that could not be reached at start-up: left alone)
    if not Path(want_data).parent.is_dir():
        return None
    return sync_forward(data_dir, config_path, want_data, want_cfg, threshold, skip=NEVER_COPY + HEAVY)


def pending_folder_restart(running_data_dir, home=None, base=None):
    """True when the saved choice of folder is another one than this run is using (a restart is needed)."""
    if flag_on(base):
        return False                                # portable mode decides while it is on
    root = custom_root(home)
    want = custom_paths(root)[0] if root is not None and _usable_root(root) else default_paths(home)[0]
    return _norm(want) != _norm(running_data_dir)


def pending_restart(running_portable, base=None):
    """True when the switch says something else than the way Toolbox is running now (a restart is needed)."""
    return flag_on(base) != bool(running_portable)
