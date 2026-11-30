"""Windows notifications (the pop-ups in the corner of the screen).

Off by default: nothing here sends anything until "Let Toolbox send notifications" is switched on in
Settings > Notifications. `send()` is the only function the tools call; it checks the switch itself.

How it is sent: a small hidden PowerShell call shows a normal Windows toast under the name "Toolbox"
(the name is registered once for the current user, no admin rights needed). If Windows can't show it
(for example Focus assist is on, or PowerShell is blocked) the problem is returned/ignored - a notification
is never worth an error window.
"""
import base64
import json
import subprocess
import sys
import threading
import time

from toolbox_app import system

SETTING = "notifications"
APP_ID = "Toolbox.App"
APP_NAME = "Toolbox"
IS_WIN = sys.platform == "win32"
MAX_PER_MINUTE = 6              # a runaway tool can never flood the screen
DUPLICATE_SECONDS = 3           # the same text again within this time is dropped
TITLE_MAX = 80
BODY_MAX = 220

_backend = None                 # tests replace this: fn(title, body, url) -> (ok, problem)
_recent = []                    # (time, title, body) of what was sent lately
_lock = threading.Lock()
_registered = False


def enabled():
    return bool(system.get_setting(SETTING, False))


def set_enabled(on):
    system.set_setting(SETTING, bool(on))


def set_backend(fn):
    """Replace the thing that really shows the notification (the automatic tests do this)."""
    global _backend
    _backend = fn


def clip(text, limit):
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _allowed_now(title, body, now):
    """False when this would be a duplicate or the last minute already had too many."""
    with _lock:
        _recent[:] = [r for r in _recent if now - r[0] < 60]
        if any(r[1] == title and r[2] == body and now - r[0] < DUPLICATE_SECONDS for r in _recent):
            return False
        if len(_recent) >= MAX_PER_MINUTE:
            return False
        _recent.append((now, title, body))
        return True


def safe_url(url):
    """Only ordinary web links may be attached to a notification."""
    url = str(url or "").strip()
    return url if url.lower().startswith(("http://", "https://")) and len(url) < 2000 else ""


def toast_script(title, body, url=""):
    """The PowerShell text that shows one toast. The texts travel as base64 JSON, so no quoting can break it."""
    payload = base64.b64encode(json.dumps(
        {"t": title, "b": body, "u": url, "id": APP_ID}, ensure_ascii=False).encode("utf-8")).decode("ascii")
    return (
        "$ErrorActionPreference = 'Stop'\n"
        f"$d = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{payload}')) | ConvertFrom-Json\n"
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null\n"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null\n"
        "$t = [Security.SecurityElement]::Escape($d.t)\n"
        "$b = [Security.SecurityElement]::Escape($d.b)\n"
        "$u = [Security.SecurityElement]::Escape($d.u)\n"
        "if ($d.u) { $open = \"activationType='protocol' launch='$u'\" } else { $open = '' }\n"
        "$xml = New-Object Windows.Data.Xml.Dom.XmlDocument\n"
        "$xml.LoadXml(\"<toast $open><visual><binding template='ToastGeneric'><text>$t</text><text>$b</text></binding></visual></toast>\")\n"
        "$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)\n"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($d.id).Show($toast)\n")


def _register_app_name():
    """Tell Windows that notifications from 'Toolbox.App' are called 'Toolbox' (per user, no admin needed)."""
    global _registered
    if _registered or not IS_WIN:
        return
    _registered = True
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\AppUserModelId" + "\\" + APP_ID) as k:
            winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
            winreg.SetValueEx(k, "ShowInSettings", 0, winreg.REG_DWORD, 1)
    except OSError:
        pass


def _windows_backend(title, body, url):
    _register_app_name()
    script = toast_script(title, body, url)
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    try:
        done = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
            capture_output=True, text=True, timeout=30, creationflags=0x08000000)       # no console window
    except (OSError, subprocess.SubprocessError) as e:
        return False, f"PowerShell could not be started ({e.__class__.__name__})."
    if done.returncode != 0:
        why = (done.stderr or done.stdout or "").strip().splitlines()
        return False, (why[0][:160] if why else "Windows refused the notification.")
    return True, ""


def _show(title, body, url):
    if _backend is not None:
        return _backend(title, body, url)
    if IS_WIN:
        return _windows_backend(title, body, url)
    return False, "Notifications only work on Windows."


def send(title, body="", url="", force=False, wait=False):
    """Show a notification if the person allowed them (or force=True for the Settings test button).
    Returns (sent, problem). By default it returns at once and shows the notification from a helper thread
    (starting PowerShell takes a moment); wait=True waits for the result."""
    if not force and not enabled():
        return False, "Notifications are switched off."
    title, body, url = clip(title, TITLE_MAX) or APP_NAME, clip(body, BODY_MAX), safe_url(url)
    if not force and not _allowed_now(title, body, time.time()):
        return False, "Too many notifications at once."
    if wait:
        return _show(title, body, url)
    threading.Thread(target=lambda: _show(title, body, url), daemon=True).start()
    return True, ""


def reset_throttle():
    with _lock:
        _recent.clear()
