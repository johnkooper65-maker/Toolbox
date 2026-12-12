"""Where the daily challenge keeps its state and what the player picked from the rewards (the system settings, so every part of the Toolbox can read
them: the title bar, the cursor trail, the cursor skins and the card games).

daily_challenge: the state (see daily_engine). reward_style: {"back", "felt", "face", "four" (four-colour deck on/off), "win_fx", "trail" (on/off), "trail_style", "logo_rgb" (on/off)}."""
from toolbox_app import daily_engine as de
from toolbox_app import system

STYLE_KEY = "reward_style"
STYLE_DEFAULT = {"back": "classic", "felt": "green", "face": "classic", "four": False, "win_fx": "gold", "trail": True, "trail_style": "sparkle",
                 "logo_rgb": True}


def state():
    return de.clean(system.get_setting(de.KEY, {}))


def save(st):
    system.set_setting(de.KEY, st)


def complete(day=None):
    """Today's challenge was won: keep it. Returns (state, new rewards, already_done)."""
    st, new, already = de.complete(state(), day)
    if not already:
        save(st)
    return st, new, already


def style():
    raw = system.get_setting(STYLE_KEY, {})
    out = dict(STYLE_DEFAULT)
    if isinstance(raw, dict):
        for k in STYLE_DEFAULT:
            if k in raw and type(raw[k]) is type(STYLE_DEFAULT[k]):
                out[k] = raw[k]
    return out


def set_style(**kw):
    out = style()
    for k, v in kw.items():
        if k in STYLE_DEFAULT:
            out[k] = v
    system.set_setting(STYLE_KEY, out)
    return out


def back_key():
    key = de.pick(de.BACKS, style()["back"], state(), "classic")
    if key == "custom":                                    # your own picture: only when it has been made
        from toolbox_app import card_back_engine
        if not card_back_engine.exists():
            return "classic"
    return key


def card_back():
    """(back colour, pattern colour) of the card backs in use."""
    key = back_key()
    return de.BACKS[key][2], de.BACKS[key][3]


def card_face():
    """The colour of the card faces in use."""
    key = de.pick(de.FACES, style()["face"], state(), "classic")
    return de.FACES[key][2]


def suit_colors():
    """{suit: colour} for the suits that are not the usual red / black (the four-colour deck), else {}."""
    return dict(de.FOUR_COLOURS) if de.has(state(), "four_colour") and style()["four"] else {}


def win_fx():
    """The win shower in use: "gold", "rainbow" or "off"."""
    st = state()
    want = style()["win_fx"]
    if want in de.WIN_FX and (de.WIN_FX[want][1] is None or de.has(st, de.WIN_FX[want][1])):
        return want
    return "gold" if de.has(st, "gold_win") else "off"


def felt():
    """(table colour, empty-slot line colour) in use."""
    st = state()
    key = de.pick(de.FELTS, style()["felt"], st, "green")
    return de.FELTS[key][2], de.FELTS[key][3]


def logo_rgb_on():
    return de.has(state(), "logo_rgb") and bool(style()["logo_rgb"])


def trail_on():
    return de.has(state(), "trail") and bool(style()["trail"])


def trail_style():
    key = de.pick(de.TRAILS, style()["trail_style"], state(), "sparkle")
    return key, de.TRAILS[key]


def gold_win_on():
    return win_fx() != "off"


def arcade_gold_on():
    return de.has(state(), "arcade_gold")
