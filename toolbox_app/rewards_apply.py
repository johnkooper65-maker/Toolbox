"""Puts the Daily challenge rewards to work after one was won or switched (the rainbow logo, the cursor trail, the cursor skin)."""
from toolbox_app import cursor_trail, title_colors


def apply_all(launcher):
    try:
        title_colors.logo_changed()
    except Exception:                                    # noqa: BLE001
        pass
    if launcher is None:
        return
    try:
        cursor_trail.sync(launcher)
    except Exception:                                    # noqa: BLE001
        pass
    try:
        launcher.secrets.apply_cursor_skin()
    except Exception:                                    # noqa: BLE001
        pass
