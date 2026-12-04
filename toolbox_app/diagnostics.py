"""'Copy diagnostics': one block of text about this copy of Toolbox that can be pasted into a message when something
does not work. It holds the version, the PC, a short summary of the settings (no secrets, no personal content, no
user name in paths) and the end of the error log. Nothing leaves the PC: it is only copied to the clipboard."""
import os
import platform
import re
import shutil
import sys
import time
from pathlib import Path

from toolbox_app import core
from toolbox_app.about import VERSION

SECRET_WORDS = {"key", "keys", "token", "tokens", "secret", "secrets", "password", "passwords", "passwd", "pass", "cookie",
                "cookies", "auth", "authorization", "webhook", "webhooks", "credential", "credentials", "license",
                "licence", "session", "bearer", "pin", "salt", "hash", "signature", "sid", "api", "otp", "totp"}
SECRET_ENDINGS = ("key", "keys", "token", "tokens", "secret", "password", "cookie")
TOKEN_LIKE = re.compile(r"[A-Za-z0-9_\-+/=.]{28,}")
LOG_LINES = 80
MAX_VALUE = 80


def is_secret_name(name):
    """True for a setting whose name says it holds a secret (api_key, authToken, webhook, ...)."""
    low = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", str(name)).lower()
    tokens = [t for t in re.split(r"[^a-z0-9]+", low) if t]
    return any(t in SECRET_WORDS or (len(t) > 3 and t.endswith(SECRET_ENDINGS)) for t in tokens)


def hide_user(text, home=None):
    """Take the user's name out of a path or message."""
    text = str(text)
    home = str(home or Path.home())
    names = {Path(home).name, os.environ.get("USERNAME", ""), os.environ.get("USER", "")}
    for h in {home, home.replace("\\", "/")}:
        if h:
            text = text.replace(h, "~")
    for n in names:
        if n and len(n) > 2:
            text = re.sub(re.escape(n), "<user>", text, flags=re.I)
    return text


def short(value):
    s = hide_user(value)
    s = " ".join(s.split())
    if TOKEN_LIKE.fullmatch(s):
        return "<hidden>"
    s = TOKEN_LIKE.sub(lambda m: "<hidden>" if re.search(r"\d", m.group(0)) and re.search(r"[A-Za-z]", m.group(0)) and "/" not in m.group(0) and "." not in m.group(0) else m.group(0), s)
    return s if len(s) <= MAX_VALUE else s[:MAX_VALUE - 1] + "…"


def summarize(data, depth=0):
    """Settings as 'name: value' lines. Simple values are shown; lists and sections only as how many things they hold, so
    nothing personal (reminders, notes, history, file names) is copied. Names that look like secrets are hidden."""
    lines = []
    if not isinstance(data, dict):
        return lines
    for k in sorted(data, key=str):
        v = data[k]
        pad = "  " * depth
        if is_secret_name(k):
            lines.append(f"{pad}{k}: <hidden>")
        elif isinstance(v, bool) or v is None or isinstance(v, (int, float)):
            lines.append(f"{pad}{k}: {v}")
        elif isinstance(v, str):
            lines.append(f"{pad}{k}: {short(v)}")
        elif isinstance(v, (list, tuple, set)):
            lines.append(f"{pad}{k}: [{len(v)} items]")
        elif isinstance(v, dict):
            if depth < 1 and len(v) <= 40 and all(isinstance(x, (bool, int, float, str, type(None))) for x in v.values()):
                lines.append(f"{pad}{k}:")
                lines += summarize(v, depth + 1)
            else:
                lines.append(f"{pad}{k}: {{{len(v)} entries}}")
        else:
            lines.append(f"{pad}{k}: <{type(v).__name__}>")
    return lines


def tail(path, n=LOG_LINES):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return None
    return [hide_user(ln)[:300] for ln in lines[-n:]]


def size_text(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def folder_size(path, limit=20000):
    total = count = 0
    try:
        for root, _dirs, files in os.walk(path):
            for f in files:
                try:
                    total += os.path.getsize(os.path.join(root, f))
                except OSError:
                    pass
                count += 1
                if count >= limit:
                    return total, True
    except OSError:
        pass
    return total, False


def collect(launcher=None, config=None):
    """The diagnostics text. `launcher` (optional) adds what is open / set to start; `config` is for tests."""
    out = [f"Toolbox diagnostics - {time.strftime('%Y-%m-%d %H:%M')}", ""]
    out.append(f"Version: {VERSION}")
    frozen = bool(getattr(sys, "frozen", False))
    out.append(f"Running as: {'installed program' if frozen else 'Python source'} "
               f"({hide_user(Path(sys.executable).parent) if frozen else 'Python ' + platform.python_version()})")
    out.append(f"System: {platform.platform()} ({platform.machine()})")
    try:
        from toolbox_app import safemode
        out.append(f"Safe Mode: {'on' if safemode.active() else 'off'}")
    except Exception:  # noqa: BLE001
        pass
    try:
        from toolbox_app import update
        out.append(f"Can update itself: {update.can_self_update()}; update state: {update.state() or 'none'}")
    except Exception:  # noqa: BLE001
        pass
    out.append(f"ffmpeg: {'found' if core.find_ffmpeg() else 'not found'}")
    data_dir = Path(core.DATA_DIR)
    size, capped = folder_size(data_dir)
    out.append(f"Data folder: {hide_user(data_dir)} ({size_text(size)}{'+' if capped else ''})")
    try:
        free = shutil.disk_usage(data_dir if data_dir.exists() else Path.home()).free
        out.append(f"Free disk space: {size_text(free)}")
    except OSError:
        pass
    # the engines that Toolbox installs by itself
    try:
        from toolbox_app import rvc_setup
        marker = rvc_setup.marker_path()
        out.append(f"RVC engine: {'installed' if Path(marker).is_file() else 'not installed'}")
    except Exception:  # noqa: BLE001
        pass
    try:
        from toolbox_app import spotify
        if os.name == "nt":
            out.append(spotify.debug_text())
    except Exception:  # noqa: BLE001
        pass
    if launcher is not None:
        try:
            auto = sorted((launcher.custom.get("autolaunch") or {}))
            out.append(f"Tools set to start with Toolbox: {', '.join(auto) if auto else 'none'}")
            tool = getattr(launcher, "tool", None)
            out.append(f"Open tool: {type(tool).__name__ if tool else 'none'}")
        except Exception:  # noqa: BLE001
            pass
    out += ["", "Settings (secrets and personal content left out):"]
    try:
        cfg = config if config is not None else core.load_config()
    except Exception as e:  # noqa: BLE001
        cfg = {}
        out.append(f"  (settings could not be read: {e.__class__.__name__})")
    out += ["  " + ln for ln in summarize(cfg)]
    logs = [p for p in sorted(data_dir.glob("*.log"), key=lambda p: -p.stat().st_mtime)[:4]] if data_dir.exists() else []
    if not logs:
        out += ["", "Logs: none"]
    for p in logs:
        lines = tail(p)
        out += ["", f"--- {p.name} (last {len(lines or [])} lines of {size_text(p.stat().st_size)}) ---"] + (lines or ["(unreadable)"])
    return "\n".join(out) + "\n"


def copy(widget, launcher=None):
    """Put the diagnostics on the clipboard. Returns the text."""
    text = collect(launcher)
    widget.clipboard_clear()
    widget.clipboard_append(text)
    widget.update()
    return text
