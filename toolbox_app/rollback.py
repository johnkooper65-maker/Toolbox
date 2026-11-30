"""Update rollback: before an update is installed, Toolbox keeps a copy of the version you are running now. If the
new version gives trouble, Settings > Troubleshooting puts the old one back (Toolbox restarts as the old version).
Only one old copy is kept, so it takes the room of one program file, and it can be removed again.

When no copy is kept (the setting is off, or this is a fresh install), the previous version can still be fetched
from its GitHub release."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from toolbox_app import core, update
from toolbox_app.about import VERSION

META_NAME = "rollback.json"
EXE_NAME = "Toolbox.exe"
SETTING = "keep_rollback"                 # default on


def folder():
    return core.DATA_DIR / "rollback"


def enabled():
    from toolbox_app import system
    return bool(system.get_setting(SETTING, True))


def current_exe():
    """The program file of the running Toolbox, when it is a real install (not a script)."""
    return Path(sys.executable).resolve() if getattr(sys, "frozen", False) else None


def _meta_path():
    return folder() / META_NAME


def available():
    """{'version', 'size', 'saved'} for the kept copy, or None when there is none (or it's incomplete)."""
    try:
        meta = json.loads(_meta_path().read_text(encoding="utf-8"))
        exe = folder() / EXE_NAME
        if exe.is_file() and exe.stat().st_size == int(meta["size"]) and meta.get("version"):
            return {"version": str(meta["version"]), "size": exe.stat().st_size, "saved": float(meta.get("saved", 0))}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def save_current(exe=None, version=None, dest=None):
    """Keep a copy of the running program (call before an update is installed). Returns the info dict, or None when
    there is nothing to keep (not an installed copy, setting off, or the disk said no - an update never fails
    because of this)."""
    exe = Path(exe) if exe else current_exe()
    version = version or VERSION
    if exe is None or not exe.is_file():
        return None
    have = available() if dest is None else None
    if have and have["version"] == version:
        return have
    dest = Path(dest) if dest else folder()
    try:
        dest.mkdir(parents=True, exist_ok=True)
        tmp = dest / (EXE_NAME + ".part")
        shutil.copyfile(exe, tmp)
        for old in (dest / EXE_NAME, dest / META_NAME):
            old.unlink(missing_ok=True)
        os.replace(tmp, dest / EXE_NAME)
        meta = {"version": version, "size": (dest / EXE_NAME).stat().st_size, "saved": time.time()}
        (dest / META_NAME).write_text(json.dumps(meta), encoding="utf-8")
        return {"version": version, "size": meta["size"], "saved": meta["saved"]}
    except OSError:
        shutil.rmtree(dest, ignore_errors=True)
        return None


def discard(dest=None):
    """Remove the kept copy. Returns the bytes freed."""
    dest = Path(dest) if dest else folder()
    freed = 0
    try:
        freed = sum(f.stat().st_size for f in dest.rglob("*") if f.is_file())
    except OSError:
        pass
    shutil.rmtree(dest, ignore_errors=True)
    return freed


def swap_script(kept, target, pid=None):
    """The small Windows batch file that waits until Toolbox has closed, puts the kept program over the current one
    and starts it. (A running program can't be replaced, so this has to happen after it exits.)"""
    return "\r\n".join([
        "@echo off",
        "set N=0",
        ":again",
        f'copy /y "{kept}" "{target}" >nul 2>nul',
        "if not errorlevel 1 goto copied",
        "set /a N+=1",
        "if %N% geq 60 goto fail",
        "ping -n 2 127.0.0.1 >nul",
        "goto again",
        ":copied",
        f'start "" "{target}"',
        ":fail",
        '(goto) 2>nul & del "%~f0"',
        "",
    ])


def perform(kept=None, target=None, run=True):
    """Put the kept version back. Writes the swap script and starts it (the caller then closes Toolbox).
    Returns the script path. Raises OSError when there's nothing to go back to."""
    kept = Path(kept) if kept else folder() / EXE_NAME
    target = Path(target) if target else current_exe()
    info = available() if kept == folder() / EXE_NAME else {"version": "", "size": kept.stat().st_size if kept.is_file() else 0}
    if target is None:
        raise OSError("This copy of Toolbox isn't an installed program, so it can't be rolled back.")
    if not kept.is_file() or not info:
        raise OSError("There is no earlier version kept on this computer.")
    script = Path(tempfile.mkdtemp(prefix="toolbox_update_")) / "rollback.bat"     # cleaned up like other update leftovers
    script.write_text(swap_script(kept, target), encoding="ascii", errors="replace")
    if info.get("version"):
        update.set_state(installed=info["version"] if str(info["version"]).lower().startswith("v") else "v" + str(info["version"]),
                         skip="v" + VERSION.lstrip("vV"))     # don't offer the version we just left, straight away
    if run:
        flags = (0x00000008 | 0x08000000) if os.name == "nt" else 0
        subprocess.Popen(["cmd", "/c", str(script)], creationflags=flags, close_fds=True, env=update._clean_env(),
                         cwd=str(script.parent.parent))
    return script
