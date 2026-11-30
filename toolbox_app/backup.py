"""Export and import of your user data (Settings > Your data > Backup).

A backup is one ordinary .zip file:
    manifest.json            what it is, which Toolbox made it, what it contains
    config.json              everything Toolbox remembers (names, colours, favorites, tool settings, keys...)
    files/data/<path>        the files those settings point to: your icon pictures, the menu background and
                             (when you want them) the soundboard sounds

Paths inside config.json are written relative to your user folder / Toolbox's data folder
("toolbox-backup://home/Downloads/x"), so a backup made on one PC still points at the right place on another PC,
even when the Windows user name differs.

Nothing here touches the screen: the Settings page and the tests call these functions."""
import json
import os
import re
import shutil
import tempfile
import time
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath

from toolbox_app import core

FORMAT = "toolbox-backup"
FORMAT_VERSION = 1
MANIFEST = "manifest.json"
CONFIG = "config.json"
FILES_PREFIX = "files/data/"
DATA_PREFIX = "toolbox-backup://data/"
HOME_PREFIX = "toolbox-backup://home/"

# Parts of the data folder that travel with a backup. Everything else in there is a cache, a log or something
# that is downloaded again on the other PC (engines, avatars, update notes, trusted server fingerprints...).
FILE_FOLDERS = ("icons", "soundboard")
BACKGROUND_PREFIX = "background_"
SOUND_FOLDER = "soundboard"
SETTINGS_KEEP_HERE = ("autostart", "icon_refreshed")   # belong to this installation, not to the person
NOT_EXPORTED = ("killswitch", "updates")                # start-up / update bookkeeping of this PC
SAFETY_KEEP = 2                                         # automatic copies made just before an import
MAX_TOTAL_BYTES = 12 * 1024 ** 3
MAX_CONFIG_BYTES = 8 * 1024 ** 2
_DRIVE = re.compile(r"^[A-Za-z]:[\\/]")
_DROP = object()


class BackupError(Exception):
    """A problem that is worth showing to the person as it is written."""


# ------------------------------------------------------------------ small helpers
def _data_dir():
    return Path(core.DATA_DIR)


def _config_path():
    return Path(core.CONFIG_PATH)


def _read_config():
    try:
        data = json.loads(_config_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_config(cfg):
    path = _config_path()
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _looks_like_path(text):
    return (isinstance(text, str) and 3 <= len(text) <= 1024 and "\n" not in text
            and (os.path.isabs(text) or bool(_DRIVE.match(text))))


def _relative(text, root):
    """The parts of `text` below `root` (a list, empty when it is root itself), or None when it is somewhere else."""
    try:
        rel = Path(text).relative_to(root)
    except ValueError:
        return None
    parts = list(rel.parts)
    if any(p in ("..", ".") for p in parts):
        return None
    return parts


def _safe_parts(rel):
    """The path pieces of a name taken from a backup, or None when anything about them looks wrong."""
    parts = [p for p in str(rel).split("/") if p]
    for p in parts:
        if p in (".", "..") or "\\" in p or ":" in p or "\x00" in p or len(p) > 200:
            return None
    return parts


def _allowed(parts, sounds=True):
    """Is this path (below the data folder) one that belongs in a backup?"""
    if not parts:
        return False
    top = parts[0]
    if top == SOUND_FOLDER:
        return sounds and len(parts) > 1 and not (len(parts) == 2 and parts[1].startswith("new_"))
    if top in FILE_FOLDERS:
        return len(parts) > 1
    return len(parts) == 1 and top.startswith(BACKGROUND_PREFIX)


def _walk(value, fn):
    """Rebuild a settings structure with `fn` applied to every text. fn may return _DROP to leave an item out."""
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            res = _walk(item, fn)
            if res is not _DROP:
                out[key] = res
        return out
    if isinstance(value, list):
        return [r for r in (_walk(item, fn) for item in value) if r is not _DROP]
    if isinstance(value, str):
        return fn(value)
    return value


def _strings(value):
    if isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)
    elif isinstance(value, str):
        yield value


# ------------------------------------------------------------------ secrets (API keys, tokens, saved logins)
def _secret_top_keys():
    from toolbox_app import apikeys
    return [k["cfg"] for k in apikeys.KEYS if k.get("secret")]


WHOLE_SECTION_SECRETS = ("tempmail",)


def _pull_secrets(cfg):
    """Remove the keys/passwords from `cfg` (in place) and return them as a separate dict."""
    found = {}
    for key in _secret_top_keys() + list(WHOLE_SECTION_SECRETS):
        if key in cfg:
            found[key] = cfg.pop(key)
    return found


def _put_secrets(cfg, secrets):
    for key, value in secrets.items():
        cfg[key] = value


# ------------------------------------------------------------------ what a backup would hold
def sound_stats():
    """(how many sound files, their size in bytes) of the soundboard on this PC."""
    folder = _data_dir() / SOUND_FOLDER
    count = size = 0
    if folder.is_dir():
        for p in folder.rglob("*"):
            try:
                if p.is_file() and _allowed([SOUND_FOLDER] + list(p.relative_to(folder).parts)):
                    count += 0 if p.name == "library.json" else 1      # the list of names isn't a sound
                    size += p.stat().st_size
            except OSError:
                continue
    return count, size


def size_text(nbytes):
    for unit in ("bytes", "KB", "MB", "GB"):
        if nbytes < 1024 or unit == "GB":
            return f"{nbytes:.0f} {unit}" if unit == "bytes" else f"{nbytes:.1f} {unit}"
        nbytes /= 1024.0


# ------------------------------------------------------------------ export
def build_export(include_secrets=True, include_sounds=True):
    """(config for the file, {path inside the zip below files/data: file on disk}) for a backup made now."""
    data_dir, home = _data_dir(), Path.home()
    cfg = {k: v for k, v in _read_config().items() if k not in NOT_EXPORTED}
    if not include_secrets:
        _pull_secrets(cfg)
    files = {}

    def encode(text):
        if not _looks_like_path(text):
            return text
        parts = _relative(text, data_dir)
        if parts is not None:
            source = data_dir.joinpath(*parts)
            if _allowed(parts, include_sounds) and source.is_file():
                files["/".join(parts)] = source
                return DATA_PREFIX + "/".join(parts)
            return _DROP                     # a file we don't carry along: better no entry than a broken one
        parts = _relative(text, home)
        if parts is not None:
            return HOME_PREFIX + "/".join(parts)
        return text

    cfg = _walk(cfg, encode)
    if include_sounds:
        folder = data_dir / SOUND_FOLDER
        if folder.is_dir():
            for p in sorted(folder.rglob("*")):
                try:
                    parts = [SOUND_FOLDER] + list(p.relative_to(folder).parts)
                except ValueError:
                    continue
                if p.is_file() and _allowed(parts):
                    files["/".join(parts)] = p
    return cfg, files


def export_backup(dest, include_secrets=True, include_sounds=True, progress=None):
    """Write a backup to `dest` (a .zip file). Returns a short summary dict."""
    dest = Path(dest)
    cfg, files = build_export(include_secrets, include_sounds)
    sound_files = sum(1 for rel in files if rel.startswith(SOUND_FOLDER + "/") and not rel.endswith("/library.json"))
    manifest = {"format": FORMAT, "version": FORMAT_VERSION, "app_version": _app_version(),
                "created": datetime.now().isoformat(timespec="seconds"), "secrets": bool(include_secrets),
                "sounds": bool(include_sounds), "files": len(files), "sound_files": sound_files}
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".part")
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            zf.writestr(MANIFEST, json.dumps(manifest, indent=2))
            zf.writestr(CONFIG, json.dumps(cfg, indent=2))
            total = len(files)
            for n, (rel, source) in enumerate(sorted(files.items()), 1):
                if progress and (n == total or n % 5 == 1):
                    progress(f"Saving files... {n} of {total}")
                try:
                    zf.write(source, FILES_PREFIX + rel)
                except OSError:
                    continue             # a file that vanished while we were saving is not worth failing for
        os.replace(tmp, dest)
    except OSError as e:
        try:
            tmp.unlink()
        except (OSError, UnboundLocalError):
            pass
        raise BackupError(f"The backup could not be saved there ({e.strerror or e.__class__.__name__}). "
                          "Try another folder.") from e
    manifest["bytes"] = dest.stat().st_size
    manifest["path"] = str(dest)
    return manifest


def _app_version():
    try:
        from toolbox_app.about import VERSION
        return VERSION
    except ImportError:
        return ""


def default_name():
    return f"Toolbox backup {datetime.now():%Y-%m-%d}.zip"


# ------------------------------------------------------------------ reading a backup
def read_manifest(path):
    """Check that `path` is a Toolbox backup this version understands and return its manifest."""
    try:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
            if MANIFEST not in names or CONFIG not in names:
                raise BackupError("This isn't a Toolbox backup file (it was not made by Export in Toolbox).")
            if zf.getinfo(MANIFEST).file_size > 1024 * 1024:
                raise BackupError("This isn't a Toolbox backup file.")
            try:
                manifest = json.loads(zf.read(MANIFEST).decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                raise BackupError("This isn't a Toolbox backup file.") from None
            if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
                raise BackupError("This isn't a Toolbox backup file.")
            version = manifest.get("version")
            if not isinstance(version, int) or version < 1:
                raise BackupError("This backup file is damaged.")
            if version > FORMAT_VERSION:
                raise BackupError("This backup was made by a newer Toolbox. Update Toolbox first, then import it.")
            if zf.getinfo(CONFIG).file_size > MAX_CONFIG_BYTES:
                raise BackupError("This backup file is damaged (the settings in it are far too large).")
            return manifest
    except zipfile.BadZipFile:
        raise BackupError("This isn't a Toolbox backup file (it can't be opened as a .zip).") from None
    except OSError as e:
        raise BackupError(f"The file could not be read ({e.strerror or e.__class__.__name__}).") from e


def describe(manifest):
    """One or two lines for the confirmation question."""
    when = str(manifest.get("created", ""))[:10]
    ver = manifest.get("app_version") or "?"
    bits = [f"Made on {when or 'an unknown date'} with Toolbox v{ver}."]
    held = ["settings and pictures"]
    if manifest.get("sounds") and manifest.get("sound_files"):
        held.append(f"{manifest['sound_files']} soundboard sound(s)")
    if manifest.get("secrets"):
        held.append("API keys and saved logins")
    bits.append("It holds your " + ", ".join(held) + ".")
    return " ".join(bits)


# ------------------------------------------------------------------ import
class RestorePlan:
    """A backup that was checked and unpacked next to the data folder, ready to be put in place.
    prepare_restore() does the slow work (and keeps a safety copy of what you have now);
    apply() is quick; discard() throws the unpacked copy away."""

    def __init__(self, manifest, config, tmp, present, safety):
        self.manifest = manifest
        self.config = config            # still with the backup's markers in the paths
        self.tmp = Path(tmp)
        self.present = present          # {rel path below the data folder: file in tmp}
        self.safety_path = safety
        self.applied = False

    def discard(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def apply(self):
        """Put the backup in place of the current data. Returns {"missing": [saved paths that don't exist here]}."""
        data_dir, home = _data_dir(), Path.home()
        current = _read_config()

        def decode(text):
            for prefix, root in ((DATA_PREFIX, data_dir), (HOME_PREFIX, home)):
                if text.startswith(prefix):
                    parts = _safe_parts(text[len(prefix):])
                    if parts is None:
                        return _DROP
                    if root is data_dir and "/".join(parts) not in self.present and not self._keeps(parts, data_dir):
                        return _DROP
                    return str(root.joinpath(*parts))
            return text

        cfg = _walk(self.config, decode)
        for key in NOT_EXPORTED:                       # these always stay as this PC has them
            cfg.pop(key, None)
            if key in current:
                cfg[key] = current[key]
        settings = cfg.get("settings")
        if isinstance(settings, dict) or isinstance(current.get("settings"), dict):
            settings = dict(settings) if isinstance(settings, dict) else {}
            old = current.get("settings") if isinstance(current.get("settings"), dict) else {}
            for key in SETTINGS_KEEP_HERE:
                settings.pop(key, None)
                if key in old:
                    settings[key] = old[key]
            cfg["settings"] = settings
        if not self.manifest.get("secrets"):           # the backup had no keys: leave the ones on this PC alone
            _put_secrets(cfg, _pull_secrets(_copy_cfg(current)))
        trash = Path(tempfile.mkdtemp(prefix="old_", dir=str(self.tmp)))
        moved = []                                      # (what is now in trash, where it came from) for undoing
        try:
            self._swap(data_dir, trash, moved)
            _write_config(cfg)
        except Exception:
            for stash, origin in reversed(moved):
                try:
                    if origin.exists():
                        shutil.rmtree(origin, ignore_errors=True) if origin.is_dir() else origin.unlink()
                    shutil.move(str(stash), str(origin))
                except OSError:
                    pass
            raise
        self.applied = True
        missing = sorted({s for s in _strings(cfg) if _looks_like_path(s) and not os.path.exists(s)})
        self.discard()
        return {"missing": missing}

    def _keeps(self, parts, data_dir):
        """A soundboard file that the backup didn't carry but this PC already has stays valid."""
        return parts[0] == SOUND_FOLDER and not self.manifest.get("sounds") and data_dir.joinpath(*parts).exists()

    def _swap(self, data_dir, trash, moved):
        data_dir.mkdir(parents=True, exist_ok=True)

        def stash(path):
            if path.exists():
                target = trash / f"{len(moved)}_{path.name}"
                shutil.move(str(path), str(target))
                moved.append((target, path))

        # pictures and backgrounds are always replaced as a set; the soundboard only when the backup has sounds
        replace = ["icons"] + [p.name for p in data_dir.glob(BACKGROUND_PREFIX + "*") if p.is_file()]
        has_sounds = any(rel.startswith(SOUND_FOLDER + "/") for rel in self.present)
        if has_sounds:
            replace.append(SOUND_FOLDER)
        for name in replace:
            stash(data_dir / name)
        for rel, source in sorted(self.present.items()):
            target = data_dir.joinpath(*rel.split("/"))
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(source), str(target))


def _copy_cfg(cfg):
    return json.loads(json.dumps(cfg))


def safety_copy():
    """Save everything Toolbox has now, in case the import is not what the person wanted. Returns the path."""
    folder = _data_dir() / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"before-import-{datetime.now():%Y%m%d-%H%M%S-%f}.zip"      # never the name of an earlier copy
    export_backup(dest, include_secrets=True, include_sounds=True)
    old = sorted(folder.glob("before-import-*.zip"))
    for p in old[:-SAFETY_KEEP]:
        try:
            p.unlink()
        except OSError:
            pass
    return str(dest)


def prepare_restore(path, progress=None):
    """Validate the backup, save a safety copy of the current data and unpack the backup. Returns a RestorePlan."""
    manifest = read_manifest(path)
    data_dir = _data_dir()
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise BackupError(f"Toolbox's data folder can't be used ({e.strerror or e.__class__.__name__}).") from e
    if progress:
        progress("Saving a copy of what you have now...")
    try:
        safety = safety_copy()
    except (BackupError, OSError) as e:
        raise BackupError("Nothing was changed: a copy of your current data could not be saved first "
                          f"({e}).") from e
    tmp = tempfile.mkdtemp(prefix=".import_", dir=str(data_dir))
    present, total = {}, 0
    try:
        with zipfile.ZipFile(path) as zf:
            try:
                config = json.loads(zf.read(CONFIG).decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                raise BackupError("This backup file is damaged (its settings can't be read).") from None
            if not isinstance(config, dict):
                raise BackupError("This backup file is damaged (its settings can't be read).")
            members = [i for i in zf.infolist() if i.filename.startswith(FILES_PREFIX) and not i.is_dir()]
            for n, info in enumerate(members, 1):
                parts = _safe_parts(info.filename[len(FILES_PREFIX):])
                if parts is None or not _allowed(parts):
                    continue                               # anything unexpected in the file is ignored
                if progress and (n == len(members) or n % 5 == 1):
                    progress(f"Unpacking... {n} of {len(members)}")
                target = Path(tmp).joinpath("files", *parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info) as src, open(target, "wb") as out:
                    while True:
                        chunk = src.read(1024 * 1024)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > MAX_TOTAL_BYTES:
                            raise BackupError("This backup is larger than Toolbox is willing to unpack.")
                        out.write(chunk)
                present["/".join(parts)] = target
    except BackupError:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    except (zipfile.BadZipFile, zipfile.LargeZipFile, EOFError, OSError, RuntimeError) as e:
        shutil.rmtree(tmp, ignore_errors=True)
        raise BackupError("This backup file is damaged or the disk is full. Nothing was changed. "
                          f"({e.__class__.__name__})") from e
    return RestorePlan(manifest, config, tmp, present, safety)
