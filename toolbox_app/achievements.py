"""Useless achievements ("super secret setting" in the Testers window).

When the switch is on, doing things for the first time pops up a small achievement and the list can be read in
Silly > Achievements. Collect every one and the window's title bar turns gold. Nothing here does anything useful.

The state (what was earned, the counters) is kept in the settings file under "achievements"."""
import hashlib
import re
import sys
import time

from toolbox_app.core import load_config, save_config

SETTING = "secret_setting"                 # the switch in the Testers window (a key of system settings)
STATE_KEY = "achievements"
USELESS_STEPS = (1, 5, 50, 100, 1000)
HOUR_STEPS = (1, 5, 50)
LONG_OPEN_HOURS = 12
VIEW_STYLES = ("grid", "list", "workspace")
GOLD = "#FFD700"
# The hidden things: id -> (achievement title, what it was about, what it unlocks). Nothing here says how to find one: the
# description is only shown once it is earned, and the list shows "???" until then.
SECRETS = (
    ("pickaxe", "Mining the matrix", "You broke the menu with a pickaxe and saw what is behind it.",
     "Bragging rights. The red button has retired."),
    ("konami", "Cheat code accepted", "You typed a famous cheat code inside the Mini arcade.",
     "Cheat buttons in some Mini arcade games: freeze the ghosts, see the dealer's hand and more."),
    ("matrix", "Crack in the matrix", "You found the crack and broke the window.",
     "The hammer in Silly, to put cracks in the Toolbox."),
    ("windy", "Gone with the wind", "You caught the cursor that dashes across the screen.",
     "Cursor skins in Settings > Appearance."),
    ("plus", "Broken free", "You poked the + button until it broke free.", "You can move the + button to any corner."),
    ("colour", "Colourful and free", "You gave every letter of the title a colour.",
     "Title colours in Settings > Appearance."),
    ("perfect", "Perfect timing", "You stopped the stopwatch on exactly .00.",
     "Stopwatch looks: right-click the stopwatch to pick Neon, Gold or Retro."),
)
SECRET_IDS = tuple(s[0] for s in SECRETS)
SECRET_PREFIX = "secret:"
LOCKED_TITLE, LOCKED_TEXT = "???", "A secret achievement. Keep poking around."


def secret_info(sid):
    return next((s for s in SECRETS if s[0] == sid), None)


def _hash(text):
    return hashlib.sha256(("toolbox-achievements:" + str(text)).encode("utf-8")).hexdigest()


_UNLOCK_HASH = "fd27c30a116542e3416f342e28011debc7636b8a205a6010613ab51d576ed823"


def code_unlocks(text):
    """True when `text` is the secret code (the password prompt hands everything typed to this first)."""
    return _hash(str(text).strip()) == _UNLOCK_HASH


_HIDDEN = {"7fe0008ee4c5a47ae0ec4745e31e95c5999e490d0ee67e489dd2f6b549b05653": "cyoc",
           "07371a60ba15043716cd14ba536dc0475eab67348e9f496485417ac24f9d215a": "pickaxe",
           "abde921fe7f7c262f76eec876f5d45d3c9fbedefba27e12c7d14c6f69d9a094b": "spicychat",
           "5c7ea4e0b0b34f9a5e2fb7f38fd7fe02609e1ef7b5e0fac6277b584bf158be03": "cursor",
           "dfcb5bdb132edc91f342fe8f3291c04526de307157b1a039516598d73617d20a": "spawn_cursor"}
_HIDDEN["c316be6a4d94b9eb18b0af64c69b1c6cfb9c98cf413f2aa52826705c0589b625"] = "modmanager"        # brings the removed Mod manager back
_HIDDEN_ANY_CASE = {"b806648d600984855238edf48e224cf780d28d1e5ea1ba5380a68828b40c3e04": "fixdaily",
                    "8bd1eae310cff43b85c816c43d4ab7523730577afd14b13469917c96a22461b8": "freeshield",        # the streak is put back to the longest one
                    "4c4be697bccc072937452f0ad2eaac7f67402518137c79c5508ced9b45ad5388": "jeopardy"}        # opens the Jeopardy tool           # typed in capitals, small letters or both (the code is hashed upper-case)
HIDDEN_LISTENERS = []                      # called with the name of a hidden thing when its code was typed in the password prompt


def hidden_code(text):
    """The hidden thing a typed code opens ("cyoc", "pickaxe", "spicychat"), or None."""
    text = str(text).strip()
    return _HIDDEN.get(_hash(text)) or _HIDDEN_ANY_CASE.get(_hash(text.upper()))


def run_hidden(action):
    for fn in list(HIDDEN_LISTENERS):
        try:
            fn(action)
        except Exception:                  # noqa: BLE001 - a listener whose window is gone must not stop the others
            pass


INSTANCE = None                            # the launcher's Achievements (so tools can report without knowing the launcher)


def note(name):
    """A tool did something worth an achievement: client / clock / stopwatch / background."""
    if INSTANCE is not None:
        INSTANCE.event(name)


def secret(sid):
    """A hidden thing was finished: its achievement (and a pop-up that says what it unlocks)."""
    if INSTANCE is not None:
        return INSTANCE.secret_found(sid)
    return False


def secrets_found():
    """The ids of the hidden things found so far (kept also while achievements are switched off)."""
    if INSTANCE is not None:
        return set(INSTANCE.secrets_found())
    return set()


def count(name):
    """A counter went up (the useless button)."""
    if INSTANCE is not None:
        return INSTANCE.bump(name)
    return 0


def enabled():
    from toolbox_app import system
    return bool(system.get_setting(SETTING, False))


CHANGE_LISTENERS = []                       # called (no arguments) the moment an achievement is earned, all are unlocked or they are reset
LISTENERS = []                              # called (no arguments) after the switch changed; Silly uses this to show / hide its tab


def set_enabled(on):
    from toolbox_app import system
    was = enabled()
    system.set_setting(SETTING, bool(on))
    if on and not was and INSTANCE is not None:
        INSTANCE.started = INSTANCE.clock()       # "open for 12 hours straight" counts from the moment it was switched on
    if on and INSTANCE is not None:
        INSTANCE.sync_secrets()                  # secrets found while achievements were off count now (quietly)
    if INSTANCE is not None and getattr(INSTANCE, "on_change", None):
        INSTANCE.on_change()
    for fn in list(LISTENERS):
        try:
            fn()
        except Exception:                        # noqa: BLE001 - a listener whose window is gone must not stop the others
            pass


# ================================================================ the list
def fixed_list():
    """(id, title, description) of every achievement that isn't about one particular tool."""
    out = [
        ("styles", "Window shopper", "Try every way of looking at the menu: grid, list and workspace."),
        ("client", "Interior decorator", "Customise how Toolbox looks."),
        ("clock", "Watchmaker", "Customise the clock."),
        ("stopwatch", "Ready, set, go", "Open the stopwatch."),
        ("background", "A room with a view", "Change the background."),
    ]
    for n in USELESS_STEPS:
        out.append((f"useless{n}", f"Button masher {n}" if n > 1 else "Button curious",
                    "Press the useless button once." if n == 1 else f"Press the useless button {n} times."))
    for h in HOUR_STEPS:
        out.append((f"hours{h}", f"{h} hour{'s' if h != 1 else ''} well wasted", f"Use Toolbox for {h} hour{'s' if h != 1 else ''} in total."))
    out.append(("open12", "Never sleeps", f"Keep Toolbox open for {LONG_OPEN_HOURS} hours in a row (the tray counts)."))
    for sid, title, what, unlock in SECRETS:
        out.append((SECRET_PREFIX + sid, title, what + " Unlocks: " + unlock))
    return out


def tool_list(tools=None):
    """(id, title, description, 18+?) for each visible tool: open it for the first time (hidden tools have none)."""
    if tools is None:
        from toolbox_app.registry import TOOLS
        tools = TOOLS
    out = []
    for e in tools:
        if e.get("secret"):
            continue                       # a hidden tool (CYOC reader, SpicyChat) has no achievement: nobody could earn it without the code
        eid = e.get("id") or e["name"]
        out.append(("tool:" + eid, "First steps: " + e["name"], f"Open {e['name']} for the first time.", bool(e.get("adult"))))
    return out


def everything(tools=None, adult=False):
    """[(id, title, description)] of all achievements that can be earned (18+ tools only when 18+ is on)."""
    items = [(i, t, d) for i, t, d in fixed_list()]
    items += [(i, t, d) for i, t, d, ad in tool_list(tools) if adult or not ad]
    return items


# ================================================================ state
class Achievements:
    def __init__(self, announce=None, tools=None, adult=lambda: False, clock=time.time, state=None):
        self.announce = announce or (lambda title, text: None)
        self.tools = tools
        self.adult = adult
        self.clock = clock
        self.started = clock()
        self._state = state if state is not None else self._load()
        self._dirty = False
        self._seen_styles = set(self._state.get("styles") or [])

    # ---- storage
    @staticmethod
    def _load():
        data = load_config().get(STATE_KEY)
        return data if isinstance(data, dict) else {}

    def save(self):
        if self._dirty:
            save_config({STATE_KEY: self._state})
            self._dirty = False

    @property
    def done(self):
        d = self._state.get("done")
        if not isinstance(d, dict):
            d = self._state["done"] = {}
        return d

    def count(self, name):
        try:
            return int((self._state.get("counts") or {}).get(name, 0))
        except (TypeError, ValueError):
            return 0

    def seconds(self):
        try:
            return float(self._state.get("seconds", 0))
        except (TypeError, ValueError):
            return 0.0

    # ---- earning
    def _changed(self):
        """Tell everything that shows achievements, right now: the title bar, the list in Silly, Settings."""
        fn = getattr(self, "on_change", None)
        for f in ([fn] if fn else []) + list(CHANGE_LISTENERS):
            try:
                f()
            except Exception:                    # noqa: BLE001 - a listener whose window is gone must not stop the others
                pass

    def title_of(self, aid):
        for i, t, _d in everything(self.tools, True):
            if i == aid:
                return t, _d
        return aid, ""

    def announcement(self, aid):
        """(title, text, header) of the pop-up for an achievement: a secret also says what it unlocks."""
        title, text = self.title_of(aid)
        if aid.startswith(SECRET_PREFIX):
            return title, text, "Secret achievement unlocked"
        return title, text, None

    def award(self, aid, quiet=False):
        """Earn an achievement (once). Returns True when it was new. Does nothing while the switch is off."""
        if not enabled() or aid in self.done:
            return False
        self.done[aid] = int(self.clock())
        self._dirty = True
        self.save()
        if not quiet and enabled():
            title, text, header = self.announcement(aid)
            self._announce(title, text, header)
        if self.complete() and not self._state.get("gold"):
            self._state["gold"] = True
            self._dirty = True
            self.save()
            if not quiet and enabled():
                self._announce("Achievement hunter", "You have every achievement. The title bar is gold now.")
        self._changed()
        return True

    def _announce(self, title, text, header=None):
        try:
            self.announce(title, text, header)
        except TypeError:                                     # an announcer that only takes (title, text)
            self.announce(title, text)

    def secrets_found(self):
        d = self._state.get("secrets")
        return {k for k in d if k in SECRET_IDS} if isinstance(d, dict) else set()

    def secret_found(self, sid):
        """A hidden thing was finished. Remembered always; the achievement is earned when achievements are on (and when they are
        switched on later). The pop-up says what it unlocks. Returns True the first time."""
        info = secret_info(sid)
        if info is None:
            return False
        found = self._state.setdefault("secrets", {})
        new = sid not in found
        if new:
            found[sid] = int(self.clock())
            self._dirty = True
            self.save()
        aid = SECRET_PREFIX + sid
        if enabled():
            return self.award(aid)
        if new:
            self._announce("Secret found: " + info[1], "Unlocked: " + info[3], "Secret unlocked")
        return new

    def sync_secrets(self):
        for sid in self.secrets_found():
            self.award(SECRET_PREFIX + sid, quiet=True)

    def tool_opened(self, tool_id):
        if not tool_id:
            return False
        aid = "tool:" + str(tool_id)
        if aid not in {i for i, _t, _d in everything(self.tools, True)}:
            return False                                      # a hidden tool: opening it earns nothing and shows no pop-up
        return self.award(aid)

    def view_style(self, style):
        if style not in VIEW_STYLES or not enabled():
            return
        self._seen_styles.add(style)
        self._state["styles"] = sorted(self._seen_styles)
        self._dirty = True
        if all(s in self._seen_styles for s in VIEW_STYLES):
            self.award("styles")
        else:
            self.save()

    def event(self, name):
        """client / clock / stopwatch / background"""
        if name in ("client", "clock", "stopwatch", "background"):
            self.award(name)

    def bump(self, name, by=1):
        if not enabled():
            return self.count(name)
        counts = self._state.setdefault("counts", {})
        counts[name] = self.count(name) + by
        self._dirty = True
        n = counts[name]
        if name == "useless":
            for step in USELESS_STEPS:
                if n >= step:
                    self.award(f"useless{step}")
        self.save()
        return n

    def tick(self, seconds):
        """Called about once a minute with the time that passed: counts the hours and the long open session."""
        if not enabled():
            return
        self._state["seconds"] = self.seconds() + max(0.0, seconds)
        self._dirty = True
        hours = self.seconds() / 3600.0
        for h in HOUR_STEPS:
            if hours >= h:
                self.award(f"hours{h}")
        if self.clock() - self.started >= LONG_OPEN_HOURS * 3600:
            self.award("open12")
        self.save()

    # ---- looking
    def needed(self):
        return [i for i, _t, _d in everything(self.tools, self.adult())]

    def earned(self):
        return [i for i in self.needed() if i in self.done]

    def complete(self):
        need = self.needed()
        return bool(need) and all(i in self.done for i in need)

    def gold(self):
        return self.complete()

    def unlock_all(self):
        """The secret code: every achievement at once, without a pop-up for each."""
        for aid in self.needed():
            if aid not in self.done:
                self.done[aid] = int(self.clock())
        self._state["gold"] = True
        self._dirty = True
        self.save()
        self._changed()                                       # the bar turns gold and the lists fill in at once
        return True

    def reset(self):
        self._state = {}
        self._seen_styles = set()
        self._dirty = True
        self.save()
        self._changed()

    def rows(self):
        """[(title, description, earned?, date)] for the list in Silly."""
        out = []
        for i, t, d in everything(self.tools, self.adult()):
            when = self.done.get(i)
            if when is None and i.startswith(SECRET_PREFIX):
                t, d = LOCKED_TITLE, LOCKED_TEXT                  # a secret stays a secret until it is found
            out.append((t, d, when is not None, when))
        return out


# ================================================================ the title bar colour (Windows 11)
CAPTION_SETTING = "caption_color"           # the colour the person picked for the bar ("" = gold)
CAPTION_CHOICES = (("Gold", GOLD), ("White", "#FFFFFF"), ("Red", "#E5484D"), ("Orange", "#F76B15"), ("Green", "#30A46C"),
                   ("Blue", "#3E63DD"), ("Purple", "#8E4EC6"), ("Pink", "#D6409F"), ("Black", "#000000"))


def caption_color():
    """The colour the title bar should have now: None (the system's own) until every achievement is earned,
    then gold - or whatever the person picked in Settings > Appearance."""
    from toolbox_app import system
    if not (enabled() and INSTANCE is not None and INSTANCE.gold()):
        return None
    picked = str(system.get_setting(CAPTION_SETTING, "") or "")
    return picked if re.fullmatch(r"#[0-9a-fA-F]{6}", picked) else GOLD


def _colorref(color):
    r, g, b = int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)
    return b << 16 | g << 8 | r                                           # COLORREF is 0x00BBGGRR


def set_caption_color(window, color):
    """Colour the window's title bar (a "#rrggbb"; None = back to the system colour). Windows 11 only; a no-op
    elsewhere. Returns True when Windows accepted it."""
    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes
        from ctypes import wintypes
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id()) or window.winfo_id()
        dwm = ctypes.windll.dwmapi
        DWMWA_CAPTION_COLOR, DWMWA_TEXT_COLOR = 35, 36
        default = 0xFFFFFFFF
        dark_text = color is not None and sum(int(color[i:i + 2], 16) * w for i, w in ((1, 299), (3, 587), (5, 114))) > 128000
        bar = ctypes.c_uint(_colorref(color) if color else default)
        text = ctypes.c_uint((0x00000000 if dark_text else 0x00FFFFFF) if color else default)
        r1 = dwm.DwmSetWindowAttribute(wintypes.HWND(hwnd), DWMWA_CAPTION_COLOR, ctypes.byref(bar), ctypes.sizeof(bar))
        dwm.DwmSetWindowAttribute(wintypes.HWND(hwnd), DWMWA_TEXT_COLOR, ctypes.byref(text), ctypes.sizeof(text))
        return r1 == 0
    except Exception:                                                    # noqa: BLE001
        return False
