"""Use a connected PlayStation DualSense (PS5) controller's touchpad as a laptop trackpad.

  * one finger moving      = the mouse pointer moves
  * a single tap           = left click
  * a two-finger tap       = right click
  * two fingers moving     = scrolling (up / down / sideways)
  * pressing the pad down  = hold the left button (right button with two fingers)

This file is the logic: reading the controller's reports (parse_report), turning touches into mouse actions
(TouchpadMouse - pure, so it can be tested with made-up reports), the thread that reads the controller (Reader) and the
mouse output (WinMouse). The controller is read with the `hid` module (the "hidapi" package) over USB or Bluetooth;
the window is in tools/silly.py."""
import sys
import threading
import time

SONY_VID = 0x054C
DUALSENSE_PIDS = (0x0CE6, 0x0DF2)                 # DualSense, DualSense Edge
PAD_W, PAD_H = 1920, 1080                         # touch coordinates run 0..1919 and 0..1079

TAP_SECONDS = 0.28                                 # a touch shorter than this that hardly moved is a tap
TAP_MOVE = 38                                      # ...and "hardly moved" means less than this many pad units
SCROLL_UNITS = 36                                  # pad units of two-finger travel that make one scroll step
SCROLL_STEP = 40                                   # wheel units per step (120 = one notch)
MOVE_BASE = 1.15                                   # pointer pixels per pad unit at sensitivity 1.0
SENS_MIN, SENS_MAX = 0.3, 4.0
MAX_JUMP = 400                                     # a bigger jump between two reports is a glitch, not a move

HOTKEYS = {                                        # name -> virtual-key codes that must all be held (Windows)
    "Ctrl + Alt + T": (0x11, 0x12, 0x54),
    "Ctrl + Alt + P": (0x11, 0x12, 0x50),
    "Ctrl + Shift + F10": (0x11, 0x10, 0x79),
    "Ctrl + Shift + F9": (0x11, 0x10, 0x78),
}
DEFAULT_HOTKEY = "Ctrl + Alt + T"


class NoController(Exception):
    """Nothing to read: no hid module, or no DualSense connected."""


# ================================================================ reports
def parse_report(data):
    """The touchpad part of one input report (bytes, with the report id first) -> {'touches': [(id, x, y), ...],
    'click': bool}, or None for a report without touch data. USB sends report 0x01 (64 bytes), Bluetooth 0x31 (78)."""
    if not data:
        return None
    data = bytes(data)
    rid = data[0]
    if rid == 0x01 and len(data) >= 40:
        base = 1
    elif rid == 0x31 and len(data) >= 40:
        base = 2
    else:
        return None
    off = base + 32
    touches = []
    for k in range(2):
        o = off + 4 * k
        if o + 3 >= len(data):
            break
        c = data[o]
        if c & 0x80:                                # bit 7 set = no finger
            continue
        x = data[o + 1] | ((data[o + 2] & 0x0F) << 8)
        y = (data[o + 2] >> 4) | (data[o + 3] << 4)
        touches.append((c & 0x7F, x, y))
    click = bool(data[base + 9] & 0x02) if base + 9 < len(data) else False
    return {"touches": touches, "click": click}


def make_report(touches, click=False, bluetooth=False):
    """A report like the controller sends (used by the tests and the preview): touches = [(id, x, y), ...] (up to 2)."""
    base = 2 if bluetooth else 1
    size = 78 if bluetooth else 64
    data = bytearray(size)
    data[0] = 0x31 if bluetooth else 0x01
    data[base + 9] = 0x02 if click else 0
    for k in range(2):
        o = base + 32 + 4 * k
        if k < len(touches):
            tid, x, y = touches[k]
            data[o] = tid & 0x7F
            data[o + 1] = x & 0xFF
            data[o + 2] = ((x >> 8) & 0x0F) | ((y & 0x0F) << 4)
            data[o + 3] = (y >> 4) & 0xFF
        else:
            data[o] = 0x80
    return bytes(data)


# ================================================================ touches -> mouse
class TouchpadMouse:
    """Turns the touch positions into mouse actions. Feed it every report with feed(); it returns a list of actions:
    ('move', dx, dy)  ('down', 'left'|'right')  ('up', 'left'|'right')  ('click', 'left'|'right')  ('scroll', dx, dy)
    (scroll amounts are wheel units; positive dy = wheel up)."""

    def __init__(self, sensitivity=1.0, reverse_scroll=False):
        self.sensitivity = max(SENS_MIN, min(SENS_MAX, float(sensitivity)))
        self.reverse_scroll = bool(reverse_scroll)
        self.enabled = True
        self._reset()

    def _reset(self):
        self.last = {}                    # finger id -> (x, y)
        self.start_t = None
        self.start_pos = {}
        self.max_fingers = 0
        self.travel = 0.0
        self.pressed = None
        self._rx = self._ry = 0.0
        self._sx = self._sy = 0.0

    def set_enabled(self, on):
        """Turning it off lets go of anything held and forgets the fingers."""
        out = []
        if not on and self.pressed:
            out.append(("up", self.pressed))
        self.enabled = bool(on)
        self._reset()
        return out

    def set_sensitivity(self, value):
        self.sensitivity = max(SENS_MIN, min(SENS_MAX, float(value)))

    def feed(self, report, now=None):
        if not self.enabled or report is None:
            return []
        now = time.monotonic() if now is None else now
        touches = {tid: (x, y) for tid, x, y in report["touches"]}
        out = []
        # ---- the pad pressed down: hold the button
        if report["click"] and self.pressed is None and touches:
            self.pressed = "right" if len(touches) >= 2 else "left"
            out.append(("down", self.pressed))
        elif not report["click"] and self.pressed is not None:
            out.append(("up", self.pressed))
            self.pressed = None
        # ---- fingers arriving / leaving
        if touches and not self.last:
            self.start_t = now
            self.start_pos = dict(touches)
            self.max_fingers = 0
            self.travel = 0.0
            self._rx = self._ry = self._sx = self._sy = 0.0
        self.max_fingers = max(self.max_fingers, len(touches))
        # ---- movement of the fingers that were already down
        common = [t for t in touches if t in self.last]
        deltas = [(touches[t][0] - self.last[t][0], touches[t][1] - self.last[t][1]) for t in common]
        deltas = [(dx, dy) for dx, dy in deltas if abs(dx) < MAX_JUMP and abs(dy) < MAX_JUMP]
        if deltas:
            avg_x = sum(d[0] for d in deltas) / len(deltas)
            avg_y = sum(d[1] for d in deltas) / len(deltas)
            self.travel += abs(avg_x) + abs(avg_y)
            if len(touches) == 1 and self.max_fingers == 1:
                self._rx += avg_x * MOVE_BASE * self.sensitivity
                self._ry += avg_y * MOVE_BASE * self.sensitivity
                mx, my = int(self._rx), int(self._ry)
                if mx or my:
                    self._rx -= mx
                    self._ry -= my
                    out.append(("move", mx, my))
            elif len(touches) >= 2:
                sign = 1 if self.reverse_scroll else -1          # default: fingers down = page down; reversed = content follows the fingers
                self._sy += avg_y / float(SCROLL_UNITS) * sign
                self._sx += avg_x / float(SCROLL_UNITS) * -sign
                sy, sx = int(self._sy), int(self._sx)
                if sy or sx:
                    self._sy -= sy
                    self._sx -= sx
                    out.append(("scroll", sx * SCROLL_STEP, sy * SCROLL_STEP))
        # ---- all fingers up: was it a tap?
        if not touches and self.last:
            held = now - (self.start_t if self.start_t is not None else now)
            if self.travel <= TAP_MOVE and held <= TAP_SECONDS and self.pressed is None and not out:
                if self.max_fingers == 1:
                    out.append(("click", "left"))
                elif self.max_fingers >= 2:
                    out.append(("click", "right"))
            self.start_t = None
            self.max_fingers = 0
        self.last = dict(touches)
        return out


# ================================================================ mouse output
class WinMouse:
    """Moves the real pointer (Windows). Tests use a recorder instead."""
    MOVE, LEFTDOWN, LEFTUP, RIGHTDOWN, RIGHTUP, WHEEL, HWHEEL = 0x0001, 0x0002, 0x0004, 0x0008, 0x0010, 0x0800, 0x1000

    def __init__(self):
        if not sys.platform.startswith("win"):
            raise NoController("Moving the pointer only works on Windows.")
        import ctypes
        self.user32 = ctypes.WinDLL("user32")

    def _ev(self, flags, dx=0, dy=0, data=0):
        self.user32.mouse_event(flags, int(dx), int(dy), int(data) & 0xFFFFFFFF, 0)

    def apply(self, action):
        kind = action[0]
        if kind == "move":
            self._ev(self.MOVE, action[1], action[2])
        elif kind == "down":
            self._ev(self.LEFTDOWN if action[1] == "left" else self.RIGHTDOWN)
        elif kind == "up":
            self._ev(self.LEFTUP if action[1] == "left" else self.RIGHTUP)
        elif kind == "click":
            down, up = (self.LEFTDOWN, self.LEFTUP) if action[1] == "left" else (self.RIGHTDOWN, self.RIGHTUP)
            self._ev(down)
            self._ev(up)
        elif kind == "scroll":
            if action[2]:
                self._ev(self.WHEEL, data=action[2])
            if action[1]:
                self._ev(self.HWHEEL, data=action[1])


class Recorder:
    """A pretend mouse for tests: keeps every action."""

    def __init__(self):
        self.actions = []

    def apply(self, action):
        self.actions.append(action)


# ================================================================ the controller
def find_controller(hid_module):
    """The path of the first DualSense that is connected, or None."""
    if hid_module is None:
        return None
    try:
        for info in hid_module.enumerate(SONY_VID, 0):
            if info.get("product_id") in DUALSENSE_PIDS:
                return info.get("path")
    except Exception:                                  # noqa: BLE001
        return None
    return None


def load_hid():
    """The hid module, or None when the optional "hidapi" package isn't installed."""
    try:
        import hid
        return hid if hasattr(hid, "enumerate") and hasattr(hid, "device") else None
    except Exception:                                  # noqa: BLE001
        return None


class Reader:
    """Reads the controller on a thread and drives the mouse. `events` gets ('status', text), ('gone',) (the controller
    was unplugged / switched off) and ('error', text) for the window to show; the mouse is driven right here for speed.
    `hotkey_down()` -> True when the disable hotkey is held (checked every report)."""

    def __init__(self, mapper, mouse, hid_module=None, events=None, hotkey_down=None, poll_ms=40):
        self.mapper, self.mouse = mapper, mouse
        self.hid = hid_module if hid_module is not None else load_hid()
        self.events = events or (lambda *a: None)
        self.hotkey_down = hotkey_down or (lambda: False)
        self.poll_ms = poll_ms
        self.stop_flag = threading.Event()
        self.thread = None
        self.dev = None
        self._hot_latched = False

    def start(self):
        if self.hid is None:
            raise NoController("The controller library (hidapi) isn't installed.")
        path = find_controller(self.hid)
        if path is None:
            raise NoController("No DualSense controller found. Connect it with USB or Bluetooth.")
        dev = self.hid.device()
        try:
            dev.open_path(path)
        except Exception as e:                         # noqa: BLE001
            raise NoController("The controller couldn't be opened (%s). Is another program using it?" % (str(e) or e.__class__.__name__)) from None
        self.dev = dev
        self.stop_flag.clear()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        self.events("status", "Connected.")

    def stop(self):
        self.stop_flag.set()
        for act in self.mapper.set_enabled(self.mapper.enabled):          # let go of a held button
            self.mouse.apply(act)
        if self.thread is not None and self.thread is not threading.current_thread():
            self.thread.join(timeout=1.0)
        if self.dev is not None:
            try:
                self.dev.close()
            except Exception:                          # noqa: BLE001
                pass
            self.dev = None

    def _run(self):
        misses = 0
        while not self.stop_flag.is_set():
            try:
                data = self.dev.read(78, self.poll_ms)
            except Exception:                          # noqa: BLE001 - unplugged: the read fails
                self._gone()
                return
            if not data:
                misses += 1
                if misses > 100 and not find_controller(self.hid):           # ~4 s without a report and no device listed
                    self._gone()
                    return
                continue
            misses = 0
            self._hotkey()
            for act in self.mapper.feed(parse_report(bytes(data))):
                try:
                    self.mouse.apply(act)
                except Exception:                      # noqa: BLE001
                    pass

    def _hotkey(self):
        down = bool(self.hotkey_down())
        if down and not self._hot_latched:
            for act in self.mapper.set_enabled(not self.mapper.enabled):
                self.mouse.apply(act)
            self.events("enabled", self.mapper.enabled)
        self._hot_latched = down

    def _gone(self):
        for act in self.mapper.set_enabled(False):
            self.mouse.apply(act)
        self.events("gone")
        self.stop_flag.set()


# ================================================================ a session the window can start, watch and stop
def hotkey_checker(name, user32=None):
    """A function that says whether the keys of the hotkey `name` are all held right now (only those keys are asked, so
    it is cheap enough to call for every report). Always False away from Windows."""
    codes = HOTKEYS.get(name) or HOTKEYS[DEFAULT_HOTKEY]
    if user32 is None:
        if not sys.platform.startswith("win"):
            return lambda: False
        try:
            import ctypes
            user32 = ctypes.windll.user32
        except Exception:                              # noqa: BLE001
            return lambda: False

    def held():
        try:
            return all(user32.GetAsyncKeyState(vk) & 0x8000 for vk in codes)
        except Exception:                              # noqa: BLE001
            return False
    return held


class Session:
    """The trackpad while it runs. It lives as long as the program does (so leaving the Silly window doesn't switch it
    off), and the window only reads `state`: {'running', 'enabled', 'status', 'gone'}."""

    def __init__(self, hid_module=None, mouse=None, hotkey="", sensitivity=1.0, reverse=False):
        self.hid = hid_module
        self.mouse = mouse
        self.mapper = TouchpadMouse(sensitivity, reverse)
        self.hotkey_name = hotkey if hotkey in HOTKEYS else DEFAULT_HOTKEY
        self.reader = None
        self.state = {"running": False, "enabled": True, "status": "Not started.", "gone": False}

    def _event(self, kind, *args):
        if kind == "status":
            self.state["status"] = args[0]
        elif kind == "enabled":
            self.state["enabled"] = bool(args[0])
            self.state["status"] = "Trackpad on." if args[0] else "Trackpad off (hotkey)."
        elif kind == "gone":
            self.state.update(running=False, enabled=False, gone=True,
                              status="The controller was disconnected, so the trackpad is off.")
        elif kind == "error":
            self.state["status"] = str(args[0])

    def start(self):
        """Raises NoController (with a message to show) when it can't start."""
        if self.state["running"]:
            return True
        mouse = self.mouse if self.mouse is not None else WinMouse()
        self.reader = Reader(self.mapper, mouse, self.hid, self._event, hotkey_checker(self.hotkey_name))
        self.mapper.set_enabled(True)
        self.state.update(gone=False)
        self.reader.start()
        self.state.update(running=True, enabled=True, status="Connected. Touch the pad.")
        return True

    def stop(self):
        if self.reader is not None:
            self.reader.stop()
            self.reader = None
        self.state.update(running=False, status="Stopped.")

    def set_enabled(self, on):
        for act in self.mapper.set_enabled(on):
            if self.mouse is not None:
                self.mouse.apply(act)
        self.state["enabled"] = bool(on)
        self.state["status"] = "Trackpad on." if on else "Trackpad off."

    def set_hotkey(self, name):
        if name in HOTKEYS:
            self.hotkey_name = name
            if self.reader is not None:
                self.reader.hotkey_down = hotkey_checker(name)

    def alive(self):
        return bool(self.state["running"]) and self.reader is not None and not self.reader.stop_flag.is_set()
