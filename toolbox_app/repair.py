"""Repair Toolbox: checks the files Toolbox needs and puts right what it can.

 * Your settings file (and the other .json files Toolbox keeps): a damaged one is replaced by the copy kept from the
   save before it. A file with no good copy is moved aside (renamed .damaged, never deleted) so the tool starts clean.
 * The program files of an installed copy: compared with the checksums Setup recorded. Missing or changed files are put
   back by installing this same version again from its GitHub release (your settings are not touched).
 * Leftovers of earlier updates in the temp folder."""
import hashlib
import json
import shutil
import sys
from pathlib import Path

from toolbox_app import core, update

HASHES = "install_hashes.json"
MANIFEST = "install_manifest.txt"


class Problem:
    def __init__(self, kind, path, text, fixable=True):
        self.kind, self.path, self.text, self.fixable = kind, Path(path) if path else None, text, fixable

    def __repr__(self):
        return f"Problem({self.kind}, {self.path}, {self.text!r})"


def install_dir():
    return Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else None


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _json_ok(path):
    try:
        json.loads(Path(path).read_text(encoding="utf-8"))
        return True
    except (OSError, ValueError):
        return False


def check_data(data_dir=None, config_path=None):
    """Damaged .json files in the data folder."""
    data_dir = Path(data_dir or core.DATA_DIR)
    config_path = Path(config_path or core.CONFIG_PATH)
    problems = []
    if config_path.exists() and not _json_ok(config_path):
        bak = config_path.with_name(config_path.name + ".bak")
        if bak.exists() and _json_ok(bak):
            problems.append(Problem("config", config_path, "Your settings file is damaged. The copy from your last "
                                    "save can be put back.", True))
        else:
            problems.append(Problem("config-reset", config_path, "Your settings file is damaged and there is no good "
                                    "copy. It will be set aside and Toolbox starts with default settings.", True))
    try:
        files = sorted(p for p in data_dir.glob("*.json") if p.resolve() != config_path.resolve())
    except OSError:
        files = []
    for p in files:
        if not _json_ok(p):
            problems.append(Problem("data", p, f"{p.name} is damaged. It will be set aside so the tool can start "
                                    "fresh.", True))
    return problems


def check_program(dest=None):
    """Missing or changed program files, per the checksums Setup recorded."""
    dest = Path(dest) if dest else install_dir()
    if dest is None:
        return []
    problems = []
    manifest = dest / MANIFEST
    listed = []
    if manifest.is_file():
        try:
            listed = [ln.strip() for ln in manifest.read_text(encoding="utf-8").splitlines() if ln.strip()]
        except OSError:
            listed = []
    try:
        hashes = json.loads((dest / HASHES).read_text(encoding="utf-8"))
        if not isinstance(hashes, dict):
            hashes = {}
    except (OSError, ValueError):
        hashes = {}
    for rel in listed:
        if not (dest / rel).exists():
            problems.append(Problem("missing", dest / rel, f"{rel} is missing.", True))
    for rel, (size, digest) in sorted(hashes.items()):
        f = dest / rel
        if not f.is_file():
            if not any(p.path == f for p in problems):
                problems.append(Problem("missing", f, f"{rel} is missing.", True))
            continue
        try:
            if f.stat().st_size != int(size):
                problems.append(Problem("changed", f, f"{rel} is not the file Setup installed (wrong size).", True))
            elif _sha256(f) != digest:
                problems.append(Problem("changed", f, f"{rel} is not the file Setup installed (it was changed).", True))
        except (OSError, ValueError):
            problems.append(Problem("changed", f, f"{rel} can't be read.", True))
    return problems


def check_leftovers():
    root = Path(__import__("tempfile").gettempdir())
    size = n = 0
    try:
        for folder in root.iterdir():
            if folder.is_dir() and folder.name.startswith(update.TEMP_PREFIXES):
                n += 1
                size += sum(f.stat().st_size for f in folder.rglob("*") if f.is_file())
    except OSError:
        return []
    if not n:
        return []
    return [Problem("temp", root, f"{n} leftover update folder(s) in the temp folder take {size / 1e6:.0f} MB.", True)]


def scan(data_dir=None, config_path=None, dest=None):
    """Everything that looks wrong. An empty list means all is well."""
    return check_data(data_dir, config_path) + check_program(dest) + check_leftovers()


def _aside(path):
    """Rename a damaged file to <name>.damaged (a number is added when one is already there)."""
    path = Path(path)
    target = path.with_name(path.name + ".damaged")
    n = 1
    while target.exists():
        n += 1
        target = path.with_name(f"{path.name}.damaged{n}")
    path.rename(target)
    return target


def fix_data(problem):
    """Put right one config/data problem. Returns a sentence about what was done."""
    p = problem.path
    if problem.kind == "config":
        bak = p.with_name(p.name + ".bak")
        _aside(p)
        shutil.copyfile(bak, p)
        return "Settings restored from the copy of your last save."
    if problem.kind in ("config-reset", "data"):
        target = _aside(p)
        return f"{p.name} was set aside as {target.name}."
    raise ValueError(problem.kind)


def fix(problems, reinstall=None):
    """Fix what can be fixed here. Program files need the installer: `reinstall()` is called once when any program file
    is missing/changed (it starts the download); it returns a sentence. Returns a list of sentences."""
    done = []
    program = [p for p in problems if p.kind in ("missing", "changed")]
    for p in problems:
        try:
            if p.kind in ("config", "config-reset", "data"):
                done.append(fix_data(p))
            elif p.kind == "temp":
                n, freed = update.cleanup_temp()
                done.append(f"Removed {n} leftover update folder(s), {freed / 1e6:.0f} MB freed.")
        except (OSError, ValueError) as e:
            done.append(f"Couldn't fix {p.path.name if p.path else p.kind}: {e}")
    if program and reinstall is not None:
        done.append(reinstall())
    return done
