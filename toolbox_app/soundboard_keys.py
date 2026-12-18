"""Key binds for the Soundboard: press a key (or Ctrl / Alt / Shift / Windows + a key) in ANY program and the sound plays.

The logic (which combination was pressed, which sound it belongs to, capturing a new bind) is plain Python in `ComboTracker`, so it can be tested without
a keyboard. `GlobalKeys` connects it to the real keyboard with the pynput library (the same one the Auto clicker uses); without pynput there are no global keys."""
import sys
import threading

MODS = ("ctrl", "alt", "shift", "win")
MOD_NAMES = {"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "win": "Win"}
MOD_OF = {"ctrl": "ctrl", "ctrl_l": "ctrl", "ctrl_r": "ctrl", "alt": "alt", "alt_l": "alt", "alt_r": "alt", "alt_gr": "alt",
          "shift": "shift", "shift_l": "shift", "shift_r": "shift", "cmd": "win", "cmd_l": "win", "cmd_r": "win"}


def combo_id(mods, key):
    """The saved identity of a combination: the modifiers in a fixed order, then the key ("ctrl+alt|key:f5")."""
    held = "+".join(m for m in MODS if m in mods)
    return "%s|%s" % (held, key)


def combo_label(mods, key_label):
    """A readable name: "Ctrl+Alt+F5"."""
    return "+".join([MOD_NAMES[m] for m in MODS if m in mods] + [key_label])


def clean_binds(raw, valid_ids):
    """The saved binds made safe: {sound id: {"id": combo, "label": text}} for sounds that still exist; one sound per combination."""
    out, taken = {}, set()
    if not isinstance(raw, dict):
        return out
    for sid, b in raw.items():
        if sid in valid_ids and isinstance(b, dict) and isinstance(b.get("id"), str) and "|" in b["id"] and b["id"] not in taken:
            out[sid] = {"id": b["id"], "label": str(b.get("label") or b["id"].split("|", 1)[1])[:40]}
            taken.add(b["id"])
    return out


class ComboTracker:
    """Follows the keys going down and up. `binds` is {sound id: {"id", "label"}}. A pressed combination that is bound calls on_sound(sound id); while
    capturing, the next key (with the modifiers held) is handed to the capture callback instead, and Esc on its own cancels."""

    def __init__(self, on_sound=None):
        self.on_sound = on_sound
        self.binds = {}
        self.mods = set()
        self.down = set()
        self.capture = None            # callback(combo id or None, label or "") while a new bind is being waited for

    def lookup(self, combo):
        for sid, b in self.binds.items():
            if b["id"] == combo:
                return sid
        return None

    def begin_capture(self, callback):
        self.capture = callback

    def cancel_capture(self):
        cb, self.capture = self.capture, None
        if cb:
            cb(None, "")

    def press(self, kind, kid, label=""):
        """kind "mod" (kid = "ctrl" ...) or "key" (kid = the key's id, label = what to call it). Returns the sound id that was triggered, if any."""
        if kind == "mod":
            self.mods.add(kid)
            return None
        if kid in self.down:                                  # a held key repeats: only the first press counts
            return None
        self.down.add(kid)
        if self.capture is not None:
            cb, self.capture = self.capture, None
            if kid in ("key:esc", "key:escape") and not self.mods:
                cb(None, "")
            else:
                cb(combo_id(self.mods, kid), combo_label(self.mods, label or kid))
            return None
        sid = self.lookup(combo_id(self.mods, kid))
        if sid is not None and self.on_sound is not None:
            self.on_sound(sid)
        return sid

    def release(self, kind, kid):
        if kind == "mod":
            self.mods.discard(kid)
        else:
            self.down.discard(kid)

    def reset(self):
        self.mods.clear()
        self.down.clear()


# ---------------------------------------------------------------- the real keyboard
def _token(k, keyboard):
    """(kind, id, label) of a pynput key, or None."""
    if isinstance(k, keyboard.Key):
        mod = MOD_OF.get(k.name)
        if mod:
            return "mod", mod, ""
        name = k.name
        label = name.upper() if (name[:1] == "f" and name[1:].isdigit()) else name.replace("_", " ").title()
        return "key", "key:" + name, label
    vk = getattr(k, "vk", None)
    ch = getattr(k, "char", None)
    if vk is not None:
        numpad = {96 + i: "Numpad %d" % i for i in range(10)}
        numpad.update({106: "Numpad *", 107: "Numpad +", 109: "Numpad -", 110: "Numpad .", 111: "Numpad /"})
        label = numpad.get(vk) or (ch.upper() if ch and ch.isprintable() and ch.strip() else "Key %d" % vk)
        if 65 <= vk <= 90 or 48 <= vk <= 57:                  # a letter or digit: the same key whatever Ctrl / Shift does to its character
            label = chr(vk)
        return "key", "vk:%d" % vk, label
    if ch:
        return "key", "char:" + ch.lower(), ch.upper()
    return None


class GlobalKeys:
    """Listens to the whole keyboard (in the background of other programs) and feeds a ComboTracker."""

    def __init__(self, tracker):
        self.tracker = tracker
        self.listener = None
        self.lock = threading.Lock()
        self.swallow = None            # Windows only: f(key id, is_down) -> True when that key press must not reach the program underneath

    @staticmethod
    def available():
        try:
            import pynput.keyboard  # noqa: F401
            return True
        except Exception:                                    # noqa: BLE001 - pynput missing (or no display)
            return False

    def start(self):
        if self.listener is not None:
            return True
        try:
            from pynput import keyboard
        except Exception:                                    # noqa: BLE001
            return False

        def on_press(k):
            t = _token(k, keyboard)
            if t:
                with self.lock:
                    self.tracker.press(*t)

        def on_release(k):
            t = _token(k, keyboard)
            if t:
                with self.lock:
                    self.tracker.release(t[0], t[1])

        extra = {}
        if sys.platform == "win32" and self.swallow is not None:
            def event_filter(msg, data):
                hide = False
                try:
                    if msg in (0x100, 0x104, 0x101, 0x105):          # WM_KEYDOWN, WM_SYSKEYDOWN, WM_KEYUP, WM_SYSKEYUP
                        with self.lock:
                            hide = bool(self.swallow("vk:%d" % data.vkCode, msg in (0x100, 0x104)))
                except Exception:                                    # noqa: BLE001 - never break the keyboard
                    hide = False
                if hide:
                    self.listener.suppress_event()                   # (raises: the key goes nowhere)
                return True
            extra["win32_event_filter"] = event_filter
        try:
            self.listener = keyboard.Listener(on_press=on_press, on_release=on_release, **extra)
            self.listener.daemon = True
            self.listener.start()
        except Exception:                                    # noqa: BLE001
            self.listener = None
            return False
        return True

    def stop(self):
        lst, self.listener = self.listener, None
        if lst is not None:
            try:
                lst.stop()
            except Exception:                                # noqa: BLE001
                pass
        self.tracker.reset()
