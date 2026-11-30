"""Accessibility settings: reduced animations, larger interface text, improved keyboard navigation and a
high-contrast look. The choices live in the normal settings; apply() hands them to the parts that draw things."""
from toolbox_app import system

REDUCE_MOTION = "a11y_reduce_motion"
LARGE_TEXT = "a11y_large_text"
KEYBOARD = "a11y_keyboard"
HIGH_CONTRAST = "a11y_high_contrast"
TEXT_BOOST = 1.3                          # "larger interface text" makes every text this much bigger (on top of the slider)


def _on(key):
    return bool(system.get_setting(key, False))


def reduce_motion():
    return _on(REDUCE_MOTION)


def large_text():
    return _on(LARGE_TEXT)


def keyboard():
    return _on(KEYBOARD)


def high_contrast():
    return _on(HIGH_CONTRAST)


def text_boost():
    return TEXT_BOOST if large_text() else 1.0


def contrast_palette(mode):
    """Black on white / white on black with strong borders and one loud accent: the high-contrast look."""
    if mode == "light":
        return {"bg": "#ffffff", "surface": "#ffffff", "fg": "#000000", "muted": "#1a1a1a", "link": "#0000c8",
                "accent": "#0000c8", "accent_fg": "#ffffff", "accent_hover": "#00008a", "button": "#e8e8e8",
                "button_hover": "#cfcfcf", "border": "#000000", "select": "#ffd400", "row_good": "#c6f6c6",
                "row_warn": "#ffe9a0", "track_off": "#555555"}
    return {"bg": "#000000", "surface": "#0a0a0a", "fg": "#ffffff", "muted": "#e6e6e6", "link": "#5cc8ff",
            "accent": "#ffd400", "accent_fg": "#000000", "accent_hover": "#ffe55c", "button": "#1c1c1c",
            "button_hover": "#3a3a3a", "border": "#ffffff", "select": "#0040ff", "row_good": "#003d00",
            "row_warn": "#4d3b00", "track_off": "#8a8a8a"}


def apply():
    """Pass the four choices to the code that draws (call at start-up and whenever one changes)."""
    from toolbox_app import fx, theme
    theme.HIGH_CONTRAST = high_contrast()
    theme.FOCUS_RING = keyboard() or high_contrast()
    theme._PALETTE_CACHE.clear()
    theme.REDUCE_MOTION = reduce_motion()
    fx.ENABLED = not reduce_motion()
