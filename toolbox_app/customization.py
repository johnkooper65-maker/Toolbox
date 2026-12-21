"""The Customization hub (36.2): every cosmetic that can be unlocked for the Toolbox in one list, with what it needs and one place to put it on.
No Tk in here, so it can be tested without a window. The window is in tools/customization_ui.py (Settings > Appearance > Customization hub).

The colours, the clock, the cursor skins and trails and the title and logo, that the Daily challenge, the slot machine and the achievements unlock or let you choose.
Light or dark, switching it by itself, snow and the search bar are plain switches in Settings > Appearance, so they are not in here. Arcade-only rewards (the card
and board items) have their own place in the arcade.

An item is a dict: {id, name, cat, unlocked, need (text), source ("Free", "Daily challenge", "Slot machine", "Secret"), selected, order, preview (what the window draws)}."""
import sys
from toolbox_app import achievements, clock, cursor_skins, daily_engine as de, daily_store, rgbmode, slots_meta, slots_unlocks, system, theme, themes, title_colors

CATEGORIES = (
    ("scheme", "Colour schemes", "The main colour of the Toolbox's backgrounds and buttons."),
    ("accent", "Accent colour", "Highlights, switches and the selected tab."),
    ("text", "Text colour", "The colour of the text inside the Toolbox."),
    ("caption", "Window bar colour", "The bar at the top of the window (Windows 11). A reward for earning every achievement."),
    ("clock", "Clock", "The clock in the top bar (click it for a stopwatch): colour, font, size and what it shows."),
    ("skin", "Cursor skins", "The pointer inside the Toolbox."),
    ("trail", "Cursor trails", "What follows the pointer around."),
    ("title", "Title and logo", "The letters of the corner logo."),
)
# (light or dark, switching it by itself, snow and the search bar are switches in Settings > Appearance, not in here)
CAT_TITLE = {c[0]: c[1] for c in CATEGORIES}
CAT_HINT = {c[0]: c[2] for c in CATEGORIES}
SORTS = (("default", "As listed"), ("name", "Name"), ("unlocked", "Unlocked first"), ("source", "Where it comes from"))
SHOWS = (("all", "All"), ("have", "Unlocked"), ("lock", "Locked"))
SOURCE_ORDER = {"Free": 0, "Daily challenge": 1, "Slot machine": 2, "Secret": 3}


def source_of(reward_id):
    if reward_id is None:
        return "Free"
    if any(r[1] == reward_id for r in de.REWARDS):
        return "Daily challenge"
    return "Slot machine"


def need_text(reward_id):
    """What a locked item needs, in words."""
    if reward_id is None:
        return ""
    for r in de.REWARDS:
        if r[1] == reward_id:
            return "Win the Daily challenge %d days in a row (your best streak counts)." % r[0]
    u = slots_meta.UNLOCK_BY_ID.get(reward_id)
    if u:
        return "Slot machine: " + u[2]
    return "Win it in the slot machine."


def _g(launcher, name, default=None):
    return getattr(launcher, name, default) if launcher is not None else default


def _row(cat, rid, name, ok, need, source, selected, order, preview):
    return {"id": rid, "name": name, "cat": cat, "unlocked": ok, "need": "" if ok else need, "source": source, "selected": selected, "order": order, "preview": preview}


CUSTOM_ID = "__custom__"
CUSTOM_BUTTONS = {"scheme": "Any colour\u2026", "accent": "Any colour\u2026", "text": "Any colour\u2026", "clock": "Any colour\u2026", "caption": "Any colour\u2026",
                  "title": "One colour for every letter"}


def _sec(row, name):
    row["section"] = name
    return row


def _custom(cat, order):
    """The tile that opens the colour chooser (it sits last in its part of the grid, whatever the sorting)."""
    row = _row(cat, CUSTOM_ID, CUSTOM_BUTTONS[cat], True, "", "Free", False, order, {"kind": "picker"})
    row["custom"] = True
    return row


def _free(cat, rid, name, selected, order, preview):
    return _row(cat, rid, name, True, "", "Free", selected, order, preview)


TEXT_COLOURS = (("Normal", ""), ("White", "#ffffff"), ("Cream", "#f3e9d2"), ("Sky", "#9bd1ff"), ("Mint", "#9bf0c0"), ("Gold", "#ffd86b"), ("Rose", "#ffb3c7"), ("Black", "#000000"))


def items(cat, launcher=None):
    """The rows of one category (in the order they are listed)."""
    st = daily_store.state()
    if cat == "scheme":
        cur = _g(launcher, "scheme", "Default")
        out = []
        for n, (name, spec) in enumerate(theme.SCHEMES.items()):
            rid = slots_unlocks.SCHEME_UNLOCKS.get(name)
            ok = slots_unlocks.scheme_ok(name)
            out.append(_row("scheme", name, name, ok, need_text(rid), source_of(rid), name == cur, n,
                            {"kind": "scheme", "a": spec[2] if spec else "#4a7bd0", "hue": spec[0] if spec else None}))
        if cur == "Custom":
            out.append(_free("scheme", "Custom", "Your own colour", True, len(out), {"kind": "scheme", "a": _g(launcher, "scheme_color", "#9ca3af") or "#9ca3af", "hue": 0}))
        out.append(_custom("scheme", len(out)))
        return out
    if cat == "accent":
        cur = _g(launcher, "accent", "") or ""
        out, known = [], set()
        for n, (name, col) in enumerate(theme.ACCENTS.items()):
            known.add(col or "")
            out.append(_free("accent", name, name, cur == (col or ""), n, {"kind": "swatch", "a": col or "#4a7bd0", "rgb": False}))
        out.append(_free("accent", "RGB", "RGB glide", rgbmode.is_rgb(cur), len(out), {"kind": "swatch", "a": "#ff5a5a", "rgb": True}))
        if cur and not rgbmode.is_rgb(cur) and cur not in known:
            out.append(_free("accent", "Custom", "Your own colour", True, len(out), {"kind": "swatch", "a": cur, "rgb": False}))
        out.append(_custom("accent", len(out)))
        return out
    if cat == "text":
        cur = (_g(launcher, "text_color", "") or "").lower()
        out = [_free("text", col or "normal", name, cur == col, n, {"kind": "textcol", "a": col}) for n, (name, col) in enumerate(TEXT_COLOURS)]
        if cur and cur not in [c for _n, c in TEXT_COLOURS]:
            out.append(_free("text", cur, "Your own colour", True, len(out), {"kind": "textcol", "a": cur}))
        out.append(_custom("text", len(out)))
        return out
    if cat == "caption":
        cur = achievements.caption_color()
        if cur is None:                                      # locked: the same tiles, every one of them with a lock (until every achievement is earned)
            need = "Earn every achievement of the Toolbox."
            out = [_row("caption", col.lower(), name, False, need, "Achievements", False, n, {"kind": "swatch", "a": col, "rgb": False})
                   for n, (name, col) in enumerate(achievements.CAPTION_CHOICES)]
            row = _row("caption", CUSTOM_ID, CUSTOM_BUTTONS["caption"], False, need, "Achievements", False, len(out), {"kind": "picker"})
            row["custom"] = True
            out.append(row)
            return out
        out = [_free("caption", col.lower(), name, col.lower() == str(cur).lower(), n, {"kind": "swatch", "a": col, "rgb": False}) for n, (name, col) in enumerate(achievements.CAPTION_CHOICES)]
        if str(cur).lower() not in [c.lower() for _n, c in achievements.CAPTION_CHOICES]:
            out.append(_free("caption", str(cur).lower(), "Your own colour", True, len(out), {"kind": "swatch", "a": str(cur), "rgb": False}))
        out.append(_custom("caption", len(out)))
        return out
    if cat == "clock":
        cfg = clock.load_cfg()
        cur = cfg["color"]
        out = [_sec(_free("clock", "c:" + name, name, cur == col, n, {"kind": "swatch", "a": col or "#8a90a4", "rgb": False}), "Colour") for n, (name, col) in enumerate(clock.COLORS.items())]
        out.append(_sec(_free("clock", "c:RGB", "RGB glide", rgbmode.is_rgb(cur), len(out), {"kind": "swatch", "a": "#ff5a5a", "rgb": True}), "Colour"))
        if cur and not rgbmode.is_rgb(cur) and cur not in clock.COLORS.values():
            out.append(_sec(_free("clock", "c:Custom", "Your own colour", True, len(out), {"kind": "swatch", "a": cur, "rgb": False}), "Colour"))
        out.append(_sec(_custom("clock", len(out)), "Colour"))
        fams = sorted(set(clock.FONT_CHOICES) | {cfg["family"]})
        out += [_sec(_free("clock", "f:" + f, f, f == cfg["family"], 1000 + n, {"kind": "font", "family": f}), "Font") for n, f in enumerate(fams)]
        return out
    if cat == "trail":
        have = de.unlocked_ids(st)
        cur = de.pick(de.TRAILS, daily_store.style()["trail_style"], st, "sparkle")
        on = daily_store.trail_on()
        out = []
        for n, (key, spec) in enumerate(de.TRAILS.items()):
            ok = spec[1] in have
            out.append(_row("trail", key, spec[0], ok, need_text(spec[1]), source_of(spec[1]), ok and on and key == cur, n,
                            {"kind": "trail", "glyphs": list(spec[2]), "colors": list(spec[3])}))
        return out
    if cat == "skin":
        found = bool(system.get_setting(cursor_skins.UNLOCK_SETTING, False))
        reward_ids = de.skins(st)
        cur = str(system.get_setting(cursor_skins.SETTING, "") or "")
        out = [_free("skin", "", "Normal pointer", cur == "", 0, {"kind": "skin", "skin": ""})]
        for n, sk in enumerate(cursor_skins.SKINS, 1):
            sid, name = sk[0], sk[1]
            is_reward = sid in cursor_skins.REWARD_IDS
            ok = (sid in reward_ids) if is_reward else found
            rid = next((r for r, sk2 in de.REWARD_SKINS.items() if sk2 == sid), None)
            out.append(_row("skin", sid, name, ok, need_text(rid) if is_reward else "A secret hides in the Toolbox. Keep looking.",
                            source_of(rid) if is_reward else "Secret", cur == sid, n, {"kind": "skin", "skin": sid}))
        return out
    if cat == "title":
        shim = daily_store.logo_rgb_on()
        has = de.has(st, "logo_rgb")
        cols = title_colors.load_colors()
        return [_free("title", "normal", "Normal letters", not cols and not shim, 0, {"kind": "titlecol", "mode": "normal"}),
                _free("title", "rainbow", "Rainbow letters", False, 1, {"kind": "titlecol", "mode": "rainbow"}),
                _free("title", "random", "Random colours", False, 2, {"kind": "titlecol", "mode": "random"}),
                _row("title", "shimmer", "Shimmering logo", has, need_text("logo_rgb"), "Daily challenge", shim, 3, {"kind": "titlecol", "mode": "shimmer"}),
                _custom("title", 4)]
    return []


def _sorted(rows, sort):
    plain = [r for r in rows if not r.get("custom")]
    tail = [r for r in rows if r.get("custom")]
    if sort == "name":
        plain.sort(key=lambda r: r["name"].lower())
    elif sort == "unlocked":
        plain.sort(key=lambda r: (not r["unlocked"], r["order"]))
    elif sort == "source":
        plain.sort(key=lambda r: (SOURCE_ORDER.get(r["source"], 9), r["order"]))
    else:
        plain.sort(key=lambda r: r["order"])
    return plain + tail


def listing(cat, launcher=None, sort="default", show="all"):
    """The rows of a category, filtered and sorted (a category with parts, like the clock, is sorted part by part; the colour chooser tile stays last in its part)."""
    rows = items(cat, launcher)
    if show == "have":
        rows = [r for r in rows if r["unlocked"]]
    elif show == "lock":
        rows = [r for r in rows if not r["unlocked"]]
    parts = []
    for r in rows:
        if not parts or parts[-1][0] != r.get("section"):
            parts.append((r.get("section"), []))
        parts[-1][1].append(r)
    out = []
    for _sec_name, part in parts:
        out += _sorted(part, sort)
    return out


def counts(launcher=None):
    """{category: (unlocked, all)} (the colour chooser tile is no unlock, so it is not counted)."""
    out = {}
    for cat, _t, _h in CATEGORIES:
        rows = [r for r in items(cat, launcher) if not r.get("custom")]
        out[cat] = (sum(1 for r in rows if r["unlocked"]), len(rows))
    return out


CLOCK_TOGGLES = (("clock_show", "show", "Show the clock"), ("clock_seconds", "seconds", "Show seconds"), ("clock_h24", "h24", "24-hour clock"),
                 ("clock_bold", "bold", "Bold"), ("clock_italic", "italic", "Italic"))


def toggles(cat, launcher=None):
    """The switches that belong to a category: [(id, label, on, available, need)]."""
    if cat == "clock":
        cfg = clock.load_cfg()
        return [(tid, label, bool(cfg[key]), True, "") for tid, key, label in CLOCK_TOGGLES]
    if cat == "trail":
        ok = de.has(daily_store.state(), "trail")
        return [("trail", "Show the cursor trail", bool(daily_store.style()["trail"]), ok, "" if ok else need_text("trail"))]
    return []


def set_toggle(tid, on, launcher=None):
    """Switch one of the toggles. Returns True when it was changed."""
    on = bool(on)
    for t, key, _l in CLOCK_TOGGLES:
        if tid == t:
            clock.save_cfg(**{key: on})
            if launcher is not None:
                launcher.refresh_clock()
            return True
    if tid == "trail" and de.has(daily_store.state(), "trail"):
        daily_store.set_style(trail=on)
        _apply(launcher)
        return True
    return False


def clock_size(launcher=None):
    return clock.load_cfg()["size"]


def set_clock_size(n, launcher=None):
    n = max(clock.SIZE_RANGE[0], min(clock.SIZE_RANGE[1], int(n)))
    clock.save_cfg(size=n)
    if launcher is not None:
        launcher.refresh_clock()


def apply_custom(cat, color, launcher=None):
    """A colour picked with the colour chooser (the window asks for it). Returns True when it was put on."""
    color = str(color or "").lower()
    if not (color.startswith("#") and len(color) == 7):
        return False
    if cat == "scheme" and launcher is not None:
        launcher.set_look(scheme="Custom", scheme_color=color)
    elif cat == "accent" and launcher is not None:
        launcher.set_look(accent=color)
    elif cat == "text" and launcher is not None:
        launcher.set_look(text=color)
    elif cat == "clock":
        clock.save_cfg(color=color)
        if launcher is not None:
            launcher.refresh_clock()
    elif cat == "caption" and achievements.caption_color() is not None:
        system.set_setting(achievements.CAPTION_SETTING, "" if color == achievements.GOLD.lower() else color)
        if launcher is not None:
            launcher.refresh_gold()
    elif cat == "title":
        title_colors.save_colors({i: color for i in range(title_colors.LETTER_COUNT)})
        _reload_title(launcher)
    else:
        return False
    return True


def trail_note():
    """Why a trail that is on can still be invisible ('' when nothing stops it)."""
    from toolbox_app import access
    if access.reduce_motion():
        return " The trail stays hidden because Reduce motion is on (Settings > Accessibility)."
    if not sys.platform.startswith("win"):
        return " (The trail only draws on Windows.)"
    return ""


def _apply(launcher):
    try:
        from toolbox_app import rewards_apply
        rewards_apply.apply_all(launcher)
    except Exception:                                        # noqa: BLE001
        pass


def _reload_title(launcher):
    tb = getattr(launcher, "title_bar", None)
    if tb is not None:
        try:
            tb.reload()
        except Exception:                                    # noqa: BLE001
            pass


def select(cat, item_id, launcher=None):
    """Put an item on. Returns True when it was put on (False when it is locked or unknown)."""
    row = next((r for r in items(cat, launcher) if r["id"] == item_id), None)
    if row is None or not row["unlocked"] or row.get("custom"):
        return False
    L = launcher
    if cat == "scheme" and L is not None:
        if item_id != "Custom":
            L.set_look(scheme=item_id)
    elif cat == "accent" and L is not None:
        if item_id == "RGB":
            L.set_look(accent=rgbmode.RGB)
        elif item_id != "Custom":
            L.set_look(accent=theme.ACCENTS[item_id] or "")
    elif cat == "text" and L is not None:
        L.set_look(text="" if item_id == "normal" else item_id)
    elif cat == "caption":
        system.set_setting(achievements.CAPTION_SETTING, "" if item_id == achievements.GOLD.lower() else item_id)
        if L is not None:
            L.refresh_gold()
    elif cat == "clock":
        kind, _, key = item_id.partition(":")
        if kind == "c" and key != "Custom":
            clock.save_cfg(color=rgbmode.RGB if key == "RGB" else clock.COLORS[key])
        elif kind == "f":
            clock.save_cfg(family=key)
        else:
            return False
        if L is not None:
            L.refresh_clock()
    elif cat == "skin":
        hub = getattr(L, "secrets", None)
        if hub is None:
            system.set_setting(cursor_skins.SETTING, item_id if cursor_skins.skin(item_id) else "")
        else:
            hub.set_cursor_skin(item_id)
    elif cat == "trail":
        daily_store.set_style(trail_style=item_id, trail=True)
        _apply(L)
    elif cat == "title":
        if item_id == "shimmer":
            daily_store.set_style(logo_rgb=True)
        elif item_id == "normal":
            daily_store.set_style(logo_rgb=False)
            title_colors.save_colors({})
        elif item_id == "rainbow":
            title_colors.save_colors({i: title_colors.rainbow_color(i, 0.0) for i in range(title_colors.LETTER_COUNT)})
        elif item_id == "random":
            title_colors.save_colors({i: title_colors.random_color() for i in range(title_colors.LETTER_COUNT)})
        _apply(L)
        _reload_title(L)
    else:
        return False
    return True
