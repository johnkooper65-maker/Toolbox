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


def regular_paths(home=None):
    """(data folder, settings file) in the user folder: what Toolbox uses normally."""
    home = Path(home) if home else Path.home()
    return home / ".toolbox_data", home / ".toolbox_config.json"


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


def resolve(base=None, home=None):
    """Decide at start-up (core.py calls this once): portable folder when the switch is on and the place can be written
    to, otherwise the user folder."""
    data, cfg = regular_paths(home)
    if not flag_on(base):
        return Location(data, cfg, False)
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


def copy_files(src_dir, dst_dir, old, new, only_missing=False, newer_than=None, margin=SAME_TIME):
    """Copy files of `src_dir` to `dst_dir`: the ones that are missing there, and (unless only_missing) the ones that
    differ and are newer here. `newer_than` limits it to files changed after that moment. Never deletes."""
    rep = Report()
    src_dir, dst_dir = Path(src_dir), Path(dst_dir)
    if not src_dir.is_dir():
        return rep
    for src in sorted(src_dir.rglob("*")):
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


def sync_back(pdata, pcfg, rdata, rcfg):
    """Portable -> this PC: the files and settings that changed in portable mode."""
    pdata, rdata = Path(pdata), Path(rdata)
    rep = copy_files(pdata, rdata, pdata, rdata)
    rep.settings = copy_settings(pcfg, rcfg, pdata, rdata)
    return rep


def sync_forward(rdata, rcfg, pdata, pcfg, since):
    """This PC -> portable: only what changed after the switch was turned on while Toolbox was already running."""
    rdata, pdata = Path(rdata), Path(pdata)
    rep = copy_files(rdata, pdata, rdata, pdata, newer_than=since, margin=0)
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
    if running_portable and not on:
        return sync_back(data_dir, config_path, rdata, rcfg)
    if not running_portable and on:
        since = read_flag(base).get("since")
        if not isinstance(since, (int, float)):
            return None
        return sync_forward(data_dir, config_path, pdata, pcfg, since)
    return None


def pending_restart(running_portable, base=None):
    """True when the switch says something else than the way Toolbox is running now (a restart is needed)."""
    return flag_on(base) != bool(running_portable)
