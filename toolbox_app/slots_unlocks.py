"""What the slot machine has unlocked for the rest of the Toolbox (cursor trails, win effects, card backs, table colours, colour schemes, ...).
The ids are in slots_meta.UNLOCKS. They are kept in the system setting "slots_unlocks"; daily_engine.unlocked_ids() adds them to the rewards of the
Daily challenge, so every place that asks "is this unlocked?" already knows about them."""
from toolbox_app import system

SETTING = "slots_unlocks"
_cache = None


def reload():
    global _cache
    _cache = None


def get():
    """The set of the unlock ids that were earned."""
    global _cache
    if _cache is None:
        try:
            v = system.get_setting(SETTING, [])
        except Exception:                                    # noqa: BLE001 - settings can fail on a bad disk, never break the games for it
            v = []
        _cache = {x for x in v if isinstance(x, str)} if isinstance(v, list) else set()
    return set(_cache)


def add(ids):
    """Earn some ids. Returns the ones that were new."""
    have = get()
    new = [i for i in ids if i not in have]
    if new:
        have |= set(new)
        try:
            system.set_setting(SETTING, sorted(have))
        except Exception:                                    # noqa: BLE001
            pass
        reload()
        global _cache
        _cache = have
    return new


SCHEME_UNLOCKS = {"Casino": "su_scheme_casino", "Cosmic": "su_scheme_cosmic", "Singularity": "su_scheme_singularity", "Winter": "su_scheme_winter",
                  "Brick": "su_scheme_brick", "Alpha": "su_scheme_alpha"}


def scheme_ok(name):
    """True when a colour scheme can be used (the ones from the slot machine need their unlock)."""
    rid = SCHEME_UNLOCKS.get(name)
    return rid is None or rid in get()
