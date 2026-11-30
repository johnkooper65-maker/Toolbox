"""Macros for the Auto Key Presser: a macro is a list of small steps (press a key, click, wait ...) that can be
recorded or built by hand and played back.  This file holds the parts that don't need a window or pynput, so they
can be tested anywhere: the step format, turning a recording into steps, and the player."""
import time

MAX_STEPS = 5000
MIN_WAIT_RECORDED_MS = 10          # shorter gaps between recorded events are not worth a wait step
TAP_MAX_S = 0.08                   # a key that went down and up within this time becomes one "press" step
KINDS = ("key", "text", "click", "move", "scroll", "wait")
KEY_MODES = {"tap": "Press", "down": "Hold down", "up": "Let go of"}
BUTTONS = ("left", "right", "middle")


# ================================================================ steps
def key_step(kid, label, mode="tap"):
    return {"t": "key", "mode": mode if mode in KEY_MODES else "tap", "key": kid, "label": label}


def text_step(text):
    return {"t": "text", "text": str(text)}


def click_step(button="left", count=1, x=None, y=None):
    return {"t": "click", "button": button if button in BUTTONS else "left", "count": 2 if count == 2 else 1,
            "x": None if x is None else int(x), "y": None if y is None else int(y)}


def move_step(x, y):
    return {"t": "move", "x": int(x), "y": int(y)}


def scroll_step(dy):
    return {"t": "scroll", "dy": int(dy)}


def wait_step(ms):
    return {"t": "wait", "ms": int(ms)}


def describe(step):
    """(action, details) shown in the list."""
    t = step.get("t")
    if t == "key":
        return KEY_MODES.get(step.get("mode"), "Press") + " key", step.get("label") or step.get("key", "?")
    if t == "text":
        text = step.get("text", "")
        shown = text if len(text) <= 40 else text[:37] + "..."
        return "Type text", f"\"{shown}\""
    if t == "click":
        what = {"left": "Left", "right": "Right", "middle": "Middle"}.get(step.get("button"), "Left")
        what += " double-click" if step.get("count") == 2 else " click"
        if step.get("x") is None or step.get("y") is None:
            return what, "where the mouse is"
        return what, f"at {step['x']}, {step['y']}"
    if t == "move":
        return "Move mouse", f"to {step.get('x', 0)}, {step.get('y', 0)}"
    if t == "scroll":
        dy = int(step.get("dy", 0))
        return "Scroll", f"{abs(dy)} {'up' if dy > 0 else 'down'}"
    if t == "wait":
        ms = int(step.get("ms", 0))
        return "Wait", f"{ms} ms" if ms < 1000 else f"{ms / 1000:g} seconds"
    return "?", ""


def clean_step(step):
    """A step read from the saved settings: returns a tidy copy, or None if it is unusable."""
    if not isinstance(step, dict):
        return None
    t = step.get("t")
    try:
        if t == "key":
            kid = str(step.get("key") or "")
            return key_step(kid, str(step.get("label") or kid), step.get("mode", "tap")) if kid else None
        if t == "text":
            return text_step(step.get("text", "")) if step.get("text") else None
        if t == "click":
            x, y = step.get("x"), step.get("y")
            if x is None or y is None:
                x = y = None
            return click_step(step.get("button", "left"), step.get("count", 1), x, y)
        if t == "move":
            return move_step(step["x"], step["y"])
        if t == "scroll":
            return scroll_step(step["dy"]) if int(step["dy"]) else None
        if t == "wait":
            return wait_step(max(0, int(step["ms"])))
    except (KeyError, TypeError, ValueError):
        return None
    return None


def clean_macro(item):
    """One saved macro {"name", "steps"} -> a tidy copy (or None)."""
    if not isinstance(item, dict):
        return None
    name = str(item.get("name") or "").strip()[:60] or "Macro"
    steps = [s for s in (clean_step(s) for s in (item.get("steps") or [])[:MAX_STEPS]) if s]
    return {"name": name, "steps": steps}


def keys_used(steps):
    """Ids of every key a macro presses (so a hotkey can't be pressed by the macro it controls)."""
    return {s["key"] for s in steps if s.get("t") == "key"}


def total_wait_ms(steps):
    return sum(int(s.get("ms", 0)) for s in steps if s.get("t") == "wait")


def unique_name(name, taken):
    name = (name or "Macro").strip()[:60] or "Macro"
    if name not in taken:
        return name
    n = 2
    while f"{name} ({n})" in taken:
        n += 1
    return f"{name} ({n})"


def retime(steps, ms):
    """The steps with every recorded pause replaced by one fixed pause between the actions (none after the last)."""
    ms = max(1, int(ms))
    out = []
    for s in steps:
        if s.get("t") == "wait":
            continue
        if out:
            out.append(wait_step(ms))
        out.append(dict(s))
    return out


# ================================================================ recording
def merge_recording(events):
    """Turn what the listeners saw into steps.
    events: [(time in seconds, kind, ...)]  with kind "down"/"up" (kid, label), "click" (button, x, y), "scroll" (dy).
    Gaps between events become wait steps; a key that went down and up straight away becomes one 'press'."""
    events = sorted(events, key=lambda e: e[0])
    steps = []
    last_t = None
    i = 0

    def gap(t):
        if last_t is not None and (t - last_t) * 1000 >= MIN_WAIT_RECORDED_MS:
            steps.append(wait_step(round((t - last_t) * 1000)))

    while i < len(events) and len(steps) < MAX_STEPS:
        ev = events[i]
        t, kind = ev[0], ev[1]
        gap(t)
        if kind == "down":
            kid, label = ev[2], ev[3]
            nxt = events[i + 1] if i + 1 < len(events) else None
            if nxt is not None and nxt[1] == "up" and nxt[2] == kid and nxt[0] - t <= TAP_MAX_S:
                steps.append(key_step(kid, label, "tap"))
                last_t = nxt[0]
                i += 2
                continue
            steps.append(key_step(kid, label, "down"))
        elif kind == "up":
            steps.append(key_step(ev[2], ev[3], "up"))
        elif kind == "click":
            steps.append(click_step(ev[2], 1, ev[3], ev[4]))
        elif kind == "scroll":
            steps.append(scroll_step(ev[2]))
        last_t = t
        i += 1
    return steps


# ================================================================ playing
class Player:
    """Runs a macro.  `kb` and `mouse` are pynput controllers (anything with the same methods works);
    `key_of(kid)` turns a saved key id into a key the controller understands."""

    def __init__(self, kb, mouse, key_of, buttons, clock=time.perf_counter):
        self.kb, self.mouse, self.key_of, self.buttons = kb, mouse, key_of, buttons
        self.clock = clock
        self.held = set()

    def sleep(self, stop, seconds):
        """Wait `seconds`, but wake up at once when `stop` is set.  Returns False if it was stopped."""
        if seconds <= 0:
            return not stop.is_set()
        deadline = self.clock() + seconds
        while True:
            if stop.is_set():
                return False
            remaining = deadline - self.clock()
            if remaining <= 0:
                return True
            if remaining > 0.03:
                stop.wait(remaining - 0.02)
            else:
                time.sleep(0.0005)

    def do(self, step):
        t = step["t"]
        if t == "key":
            key = self.key_of(step["key"])
            if step["mode"] == "tap":
                self.kb.press(key)
                self.kb.release(key)
            elif step["mode"] == "down":
                self.kb.press(key)
                self.held.add(step["key"])
            else:
                self.kb.release(key)
                self.held.discard(step["key"])
        elif t == "text":
            self.kb.type(step["text"])
        elif t == "click":
            if step.get("x") is not None and step.get("y") is not None:
                self.mouse.position = (step["x"], step["y"])
            self.mouse.click(self.buttons[step["button"]], 2 if step.get("count") == 2 else 1)
        elif t == "move":
            self.mouse.position = (step["x"], step["y"])
        elif t == "scroll":
            self.mouse.scroll(0, step["dy"])

    def release_held(self):
        for kid in list(self.held):
            try:
                self.kb.release(self.key_of(kid))
            except Exception:  # noqa: BLE001
                pass
        self.held.clear()

    def run(self, steps, stop, repeat=1, pause_ms=0, speed=1.0, on_step=None, on_round=None):
        """Play `steps` `repeat` times (0 = until `stop` is set).  Returns "done" or "stopped".
        on_step(index) and on_round(number) are told how far it is."""
        speed = max(0.05, float(speed))
        rounds = 0
        try:
            while not stop.is_set():
                rounds += 1
                if on_round:
                    on_round(rounds)
                for i, step in enumerate(steps):
                    if stop.is_set():
                        return "stopped"
                    if on_step:
                        on_step(i)
                    if step["t"] == "wait":
                        if not self.sleep(stop, step["ms"] / 1000.0 / speed):
                            return "stopped"
                    else:
                        self.do(step)
                if repeat and rounds >= repeat:
                    return "done"
                if not self.sleep(stop, max(pause_ms, 1 if not steps else 0) / 1000.0 / speed):
                    return "stopped"
            return "stopped"
        finally:
            self.release_held()


def parse_int(text, low, high, default=None):
    """A whole number from an entry box, kept between low and high (or `default` when it isn't a number)."""
    try:
        v = int(float(str(text).strip().replace(",", ".")))
    except ValueError:
        return default
    return max(low, min(high, v))
