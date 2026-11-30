"""Safe Mode: Toolbox starts with its third-party integrations and background features switched off, for when an
update or a setting makes it crash. Nothing is changed or deleted: the settings you had come back as soon as you
start Toolbox normally again.

Safe Mode is on when Toolbox is started with --safe-mode, when "Restart in Safe Mode" was chosen in Settings, or by
itself after Toolbox failed to start properly twice in a row."""
import os
import sys
import time

from toolbox_app.core import load_config, save_config

KEY = "safemode"                          # {"next": bool, "fails": int}
FAILS_BEFORE_AUTO = 2                     # failed starts in a row before Safe Mode switches itself on
HEALTHY_AFTER_S = 25                      # running this long counts as a good start

# What Safe Mode holds back while it is on. The stored settings stay as they are; these answers replace them.
FORCED = {
    "tray": False,                        # no tray icon (and so no hidden background running)
    "tray_download": False,               # the tray's browser-page watching
    "game_tray": False,
    "update_check": False,                # nothing is fetched from GitHub
    "update_auto": False,
    "intro": False,                       # no opening animation or jingle
    "intro_sound": False,
    "combine": False,
}
HELD_BACK = (                             # what the notice tells the person (plain words)
    "the tray icon and the browser watching for video downloads",
    "automatic update checks",
    "download, mail and reminder watching in the background",
    "tools set to open when Toolbox starts",
    "the opening animation and jingle",
    "the job queue carrying on in the background",
)

_active = False
_reason = ""


def _state():
    s = load_config().get(KEY)
    return s if isinstance(s, dict) else {}


def _set(**kw):
    save_config({KEY: {**_state(), **kw}})


def init(argv=None, env=None):
    """Decide once at start-up whether this run is a Safe Mode run. Returns the reason ('' for a normal start)."""
    global _active, _reason
    argv = sys.argv if argv is None else argv
    env = os.environ if env is None else env
    st = _state()
    reason = ""
    if "--safe-mode" in argv or "--safemode" in argv:
        reason = "asked"
    elif str(env.get("TOOLBOX_SAFE_MODE", "")).strip() in ("1", "true", "yes"):
        reason = "asked"
    elif st.get("next"):
        reason = "asked"
    elif int(st.get("fails", 0) or 0) >= FAILS_BEFORE_AUTO:
        reason = "crash"
    _active, _reason = bool(reason), reason
    if st.get("next"):
        _set(next=False)                  # "restart in Safe Mode" is for one start only
    if not reason:                        # a normal start: counts as failed until it has run for a while
        _set(fails=int(st.get("fails", 0) or 0) + 1)
    return reason


def mark_healthy():
    """Called once Toolbox has run fine for a while (and when it is closed normally)."""
    if int(_state().get("fails", 0) or 0):
        _set(fails=0)


def active():
    return _active


def reason():
    return _reason


def request_next():
    """Settings > Restart in Safe Mode: the next start is a Safe Mode start."""
    _set(next=True)


def override(key):
    """(True, value) when Safe Mode decides this setting right now."""
    if _active and key in FORCED:
        return True, FORCED[key]
    return False, None


def notice():
    """The text for the Safe Mode bar."""
    why = ("Toolbox didn't start properly the last times, so it opened in Safe Mode."
           if _reason == "crash" else "Safe Mode is on.")
    return why + " Held back for now: " + ", ".join(HELD_BACK) + ". Your settings are untouched."


def _reset_for_tests():
    global _active, _reason
    _active, _reason = False, ""
