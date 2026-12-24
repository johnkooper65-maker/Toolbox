"""Where the daily challenge keeps its state and what the player picked from the rewards (the system settings, so every part of the Toolbox can read
them: the title bar, the cursor trail, the cursor skins and the card games).

daily_challenge: the state (see daily_engine). reward_style: {"back", "felt", "face", "four" (four-colour deck on/off), "win_fx", "trail" (on/off), "trail_style", "logo_rgb" (on/off)}."""
from toolbox_app import daily_engine as de
from toolbox_app import system

STYLE_KEY = "reward_style"
STYLE_DEFAULT = {"back": "classic", "felt": "green", "face": "classic", "four": False, "win_fx": "gold", "trail": True, "trail_style": "sparkle",
                 "logo_rgb": True}


REROLL_KEY = "daily_reroll"                                 # {"day": "2026-12-13", "n": how often the FIXDAILY code was used that day}


def reroll_count(day=None):
    day = de.day_of(day)
    raw = system.get_setting(REROLL_KEY, {})
    if isinstance(raw, dict) and raw.get("day") == day and isinstance(raw.get("n"), int) and not isinstance(raw.get("n"), bool):
        return max(0, min(raw["n"], 50))
    return 0


def reroll(day=None):
    """The FIXDAILY code: today's challenge gets another deal (same game and level). Returns the new challenge."""
    day = de.day_of(day)
    system.set_setting(REROLL_KEY, {"day": day, "n": reroll_count(day) + 1})
    rolled = dice_roll_of(day)
    if rolled is not None:                                  # a die changed the challenge: another deal of that game and level
        seeds = de.ce.pool(rolled["game"], rolled["level"])
        others = [x for x in seeds if x != rolled["seed"]]
        if others:
            seed = others[de._mix(de.to_date(day).toordinal() * 31 + reroll_count(day) * 7919) % len(others)]
            system.set_setting(DICE_KEY, {"day": day, "k": dice_thrown(day), "game": rolled["game"], "level": rolled["level"], "seed": seed})
    return challenge(day)


DICE_KEY = "daily_dice_roll"                                # {"day", "k": dice thrown that day, "game", "level", "seed"} while a die changed that day's challenge


def dice_roll_of(day=None):
    """The challenge a die turned the day into, or None."""
    day = de.day_of(day)
    raw = system.get_setting(DICE_KEY, {})
    if not (isinstance(raw, dict) and raw.get("day") == day):
        return None
    k, game, level, seed = raw.get("k"), raw.get("game"), raw.get("level"), raw.get("seed")
    if not (isinstance(k, int) and not isinstance(k, bool) and k > 0 and game in de.GAMES and level in de.ce.levels(game)
            and isinstance(seed, int) and not isinstance(seed, bool)):
        return None
    return de.build(day, game, level, seed)


def dice_thrown(day=None):
    """How many dice were thrown on that day."""
    day = de.day_of(day)
    raw = system.get_setting(DICE_KEY, {})
    if isinstance(raw, dict) and raw.get("day") == day and isinstance(raw.get("k"), int) and not isinstance(raw.get("k"), bool):
        return max(0, min(raw["k"], 50))
    return 0


def can_throw(day=None):
    """A die can be thrown when one is held and the day's challenge has not been won yet."""
    day = de.day_of(day)
    st = state()
    return st["dice"] > 0 and not de.is_done(st, day)


def throw_die(day=None, rng=None):
    """Use one die: the day's challenge turns into another game or level (at random). Returns the new challenge, or None when it cannot be thrown."""
    day = de.day_of(day)
    if not can_throw(day):
        return None
    st = de.use_die(state())
    if st is None:
        return None
    new = de.dice_roll(challenge(day), rng)
    save(st)
    system.set_setting(DICE_KEY, {"day": day, "k": dice_thrown(day) + 1, "game": new["game"], "level": new["level"], "seed": new["seed"]})
    return new


def challenge(day=None):
    """The challenge of a day, with the rerolls of that day (use this, not daily_engine.challenge, wherever the deal is played)."""
    day = de.day_of(day)
    rolled = dice_roll_of(day)
    if rolled is not None:
        return rolled
    return de.challenge(day, reroll_count(day))


HINT_KEY = "daily_hints"                                    # {"id": "2026-12-13#0" (day and reroll), "n": hints used}
HINT_LIMIT = 5                                              # hints in one daily challenge (a restart does not give them back)


def _hint_id(day):
    day = de.day_of(day)
    return "%s#%d#%d" % (day, reroll_count(day), dice_thrown(day))


def hints_used(day=None):
    raw = system.get_setting(HINT_KEY, {})
    if isinstance(raw, dict) and raw.get("id") == _hint_id(day) and isinstance(raw.get("n"), int) and not isinstance(raw.get("n"), bool):
        return max(0, min(raw["n"], 1000))
    return 0


def hints_left(day=None):
    return max(0, HINT_LIMIT - hints_used(day))


def use_hint(day=None):
    """One hint was shown in the daily challenge of `day`; returns how many are left."""
    system.set_setting(HINT_KEY, {"id": _hint_id(day), "n": hints_used(day) + 1})
    return hints_left(day)


def state():
    return de.clean(system.get_setting(de.KEY, {}))


def save(st):
    system.set_setting(de.KEY, st)


def restore_streak(day=None):
    """The FREESHIELD code (see daily_engine.restore_streak). Returns (the streak before, the streak now)."""
    st = state()
    out = de.restore_streak(st, day)
    save(st)
    return out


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


def trail_usable():
    """Any trail that can be used: the Daily challenge's first trail, or any other one (the slot machine's, say) that was won without it."""
    return bool(de.available(de.TRAILS, state()))


def trail_on():
    return trail_usable() and bool(style()["trail"])


def trail_style():
    st = state()
    have = de.available(de.TRAILS, st)
    key = style()["trail_style"]
    if key not in have:                                    # (36.2: the trail of the slot machine works without the Daily challenge's first reward)
        key = "sparkle" if "sparkle" in have else (have[0] if have else "sparkle")
    return key, de.TRAILS[key]


def gold_win_on():
    return win_fx() != "off"


def arcade_gold_on():
    return de.has(state(), "arcade_gold")
