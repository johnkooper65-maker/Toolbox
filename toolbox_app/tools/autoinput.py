"""Auto Clicker and Auto Key Presser: repeat mouse clicks or key presses at a set interval,
started and stopped with a hotkey of your choice (works while another window has focus)."""
import random
import threading
import time
import tkinter as tk
from tkinter import ttk

from toolbox_app.core import BaseTool, load_config, save_config

try:                                  # installed by build.bat ("pynput")
    from pynput import keyboard, mouse
except Exception as _e:               # noqa: BLE001 - any import problem means "not available"
    keyboard = mouse = None
    PYNPUT_ERROR = f"{_e.__class__.__name__}: {_e}"
else:
    PYNPUT_ERROR = ""


UNITS = {"milliseconds": 0.001, "seconds": 1.0, "minutes": 60.0}
MIN_INTERVAL = 0.001
PAD = {"padx": 10, "pady": (10, 0)}


# ============================== pure helpers (no pynput) ==============================
def parse_number(text):
    try:
        return float(str(text).strip().replace(",", "."))
    except ValueError:
        return None


def interval_seconds(value_text, unit):
    """Interval in seconds, or None if the text isn't a positive number."""
    v = parse_number(value_text)
    if v is None or v <= 0 or unit not in UNITS:
        return None
    return max(v * UNITS[unit], MIN_INTERVAL)


def describe_interval(sec):
    if sec is None:
        return "Enter a number above 0."
    if sec < 1:
        return f"About {1 / sec:.1f} per second"
    if sec < 120:
        return f"One every {sec:g} seconds"
    return f"One every {sec / 60:.1f} minutes"


def next_delay(base, jitter_pct):
    """The wait before the next action: `base`, randomly varied by +/- jitter_pct percent."""
    if jitter_pct <= 0:
        return base
    return max(MIN_INTERVAL, base * (1 + random.uniform(-jitter_pct, jitter_pct) / 100))


def wait_until(stop, deadline):
    """Sleep until `deadline` (perf_counter time). Returns False if `stop` was set meanwhile."""
    while True:
        if stop.is_set():
            return False
        remaining = deadline - time.perf_counter()
        if remaining <= 0:
            return True
        if remaining > 0.03:
            stop.wait(remaining - 0.02)        # coarse wait, wakes early if stopped
        else:
            time.sleep(0.0005)                 # fine wait for the last few milliseconds


NUMPAD = {96 + i: f"Numpad {i}" for i in range(10)}
NUMPAD.update({106: "Numpad *", 107: "Numpad +", 109: "Numpad -", 110: "Numpad .", 111: "Numpad /"})
KEY_LABELS = {"ctrl_l": "Left Ctrl", "ctrl_r": "Right Ctrl", "shift_l": "Left Shift", "shift_r": "Right Shift",
              "alt_l": "Left Alt", "alt_r": "Right Alt", "alt_gr": "Alt Gr", "cmd": "Windows key",
              "cmd_l": "Left Windows key", "cmd_r": "Right Windows key", "caps_lock": "Caps Lock",
              "num_lock": "Num Lock", "scroll_lock": "Scroll Lock", "page_up": "Page Up",
              "page_down": "Page Down", "print_screen": "Print Screen", "esc": "Esc"}


def key_id(k):
    """A short string that identifies a key (what we save, and compare against)."""
    if isinstance(k, keyboard.Key):
        return "key:" + k.name
    vk = getattr(k, "vk", None)
    if vk is not None:
        return f"vk:{vk}"
    ch = getattr(k, "char", None)
    return ("char:" + ch.lower()) if ch else None


def key_label(k):
    """Readable name of a key for the buttons."""
    if isinstance(k, keyboard.Key):
        name = k.name
        if name in KEY_LABELS:
            return KEY_LABELS[name]
        if name[0] == "f" and name[1:].isdigit():
            return name.upper()
        return name.replace("_", " ").title()
    vk = getattr(k, "vk", None)
    if vk in NUMPAD:
        return NUMPAD[vk]
    ch = getattr(k, "char", None)
    if ch and ch.isprintable() and ch.strip():
        return ch.upper()
    return f"Key {vk}" if vk is not None else "Unknown key"


def key_from_id(kid):
    kind, _, rest = kid.partition(":")
    if kind == "key":
        return getattr(keyboard.Key, rest)
    if kind == "vk":
        return keyboard.KeyCode.from_vk(int(rest))
    return keyboard.KeyCode.from_char(rest)


# ================================== shared tool base ==================================
class AutoTool(BaseTool):
    """Start/stop hotkey, interval settings, and the worker thread. Subclasses add the
    action panel (what to click / which key) and say what one 'step' does."""
    CONFIG_KEY = ""
    NOUN = "click"
    PLURAL = "clicks"
    DEFAULTS = {}
    BLURB = ""

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        base = {"hotkey": {"id": "key:f6", "label": "F6"}, "interval": "100", "unit": "milliseconds",
                "jitter": "0", "delay": "0", "limit": "0"}
        base.update(self.DEFAULTS)
        saved = load_config().get(self.CONFIG_KEY)
        if isinstance(saved, dict):
            base.update({k: v for k, v in saved.items() if k in base})
        self.cfg = base
        self.running = False
        self.count = 0
        self.worker = None
        self.stop_event = threading.Event()
        self.listener = None
        self.capture = None            # None, "hotkey" or "key": what the next key press is for
        self._down = set()             # keys currently held (ignores auto-repeat)
        self.pal = None
        self._status_after = None
        self.build_ui()
        if keyboard is None:
            self.status.config(text="The 'pynput' library is missing. Close the Toolbox, run  py -m pip install "
                                    "--upgrade pynput  (or run build.bat), then start it again."
                                    + (f"  [{PYNPUT_ERROR}]" if PYNPUT_ERROR else ""))
            self.start_btn.config(state="disabled")
        else:
            self.start_listener()
        self.start_polling()
        self._status_after = self.after(150, self.refresh_status)

    def apply_theme_extras(self, pal):
        self.pal = pal
        self.refresh_status()

    # ---------- UI ----------
    def ui_root(self):
        """The frame the tool's page is built in (a tool with tabs puts it in its first tab)."""
        return self.body

    def build_ui(self):
        b = self.ui_root()
        tk.Label(b, text=self.BLURB, anchor="w", justify="left", fg="#666666", wraplength=740).pack(
            fill="x", padx=12, pady=(8, 0))

        # start / stop
        box = tk.LabelFrame(b, text="Start / stop")
        box.pack(fill="x", **PAD)
        row = tk.Frame(box)
        row.pack(fill="x", padx=10, pady=10)
        tk.Label(row, text="Hotkey:").pack(side="left")
        self.hotkey_btn = tk.Button(row, width=26, command=lambda: self.begin_capture("hotkey"))
        self.hotkey_btn.pack(side="left", padx=(8, 18))
        self.start_btn = tk.Button(row, text="Start", width=14, font=("Segoe UI", 11, "bold"),
                                   command=self.toggle)
        self.start_btn.pack(side="left")
        self.status_lbl = tk.Label(row, text="Stopped", font=("Segoe UI", 12, "bold"))
        self.status_lbl.pack(side="left", padx=(18, 0))
        self.count_lbl = tk.Label(row, text="", fg="#666666")
        self.count_lbl.pack(side="left", padx=(12, 0))

        # what to do (filled in by the subclass)
        self.action_box = tk.LabelFrame(b, text=self.ACTION_TITLE)
        self.action_box.pack(fill="x", **PAD)
        self.build_action(self.action_box)

        # timing
        box = tk.LabelFrame(b, text="Timing")
        box.pack(fill="x", **PAD)
        g = tk.Frame(box)
        g.pack(fill="x", padx=10, pady=10)
        tk.Label(g, text="Interval:").grid(row=0, column=0, sticky="w")
        self.interval_var = tk.StringVar(value=str(self.cfg["interval"]))
        e = tk.Entry(g, textvariable=self.interval_var, width=10, font=("Segoe UI", 11))
        e.grid(row=0, column=1, padx=(8, 6), ipady=2)
        self.unit_var = tk.StringVar(value=self.cfg["unit"] if self.cfg["unit"] in UNITS else "milliseconds")
        ttk.Combobox(g, state="readonly", width=13, textvariable=self.unit_var,
                     values=list(UNITS)).grid(row=0, column=2)
        self.rate_lbl = tk.Label(g, text="", fg="#666666")
        self.rate_lbl.grid(row=0, column=3, sticky="w", padx=(14, 0))
        self.interval_var.trace_add("write", lambda *a: self.update_rate())
        self.unit_var.trace_add("write", lambda *a: self.update_rate())

        tk.Label(g, text="Randomize by ±").grid(row=1, column=0, sticky="w", pady=(10, 0))
        self.jitter_var = tk.StringVar(value=str(self.cfg["jitter"]))
        tk.Entry(g, textvariable=self.jitter_var, width=10, font=("Segoe UI", 11)).grid(
            row=1, column=1, padx=(8, 6), pady=(10, 0), ipady=2)
        tk.Label(g, text="%   (0 = exactly on time; a little randomness looks more human)",
                 fg="#666666").grid(row=1, column=2, columnspan=2, sticky="w", pady=(10, 0))

        tk.Label(g, text="Start delay:").grid(row=2, column=0, sticky="w", pady=(10, 0))
        self.delay_var = tk.StringVar(value=str(self.cfg["delay"]))
        tk.Entry(g, textvariable=self.delay_var, width=10, font=("Segoe UI", 11)).grid(
            row=2, column=1, padx=(8, 6), pady=(10, 0), ipady=2)
        tk.Label(g, text="seconds   (time to switch to your game/window)", fg="#666666").grid(
            row=2, column=2, columnspan=2, sticky="w", pady=(10, 0))

        tk.Label(g, text="Stop after:").grid(row=3, column=0, sticky="w", pady=(10, 0))
        self.limit_var = tk.StringVar(value=str(self.cfg["limit"]))
        tk.Entry(g, textvariable=self.limit_var, width=10, font=("Segoe UI", 11)).grid(
            row=3, column=1, padx=(8, 6), pady=(10, 0), ipady=2)
        tk.Label(g, text=f"{self.PLURAL}   (0 = keep going until you stop it)", fg="#666666").grid(
            row=3, column=2, columnspan=2, sticky="w", pady=(10, 0))

        self.status = tk.Label(b, text="", anchor="w", justify="left", wraplength=740, fg="#444444")
        self.status.pack(fill="x", padx=12, pady=(12, 0))
        tk.Label(b, anchor="w", justify="left", wraplength=740, fg="#666666",
                 text="Tips: the hotkey works even when this window isn't focused, and stops everything "
                      "instantly. If the game or program you're controlling runs as administrator, start the "
                      "Toolbox as administrator too, otherwise Windows ignores the clicks and key presses."
                 ).pack(fill="x", padx=12, pady=(6, 10))
        self.update_hotkey_button()
        self.update_rate()

    ACTION_TITLE = "Action"

    def build_action(self, box):  # overridden
        pass

    def update_rate(self):
        sec = interval_seconds(self.interval_var.get(), self.unit_var.get())
        self.rate_lbl.config(text=describe_interval(sec))

    def update_hotkey_button(self):
        if self.capture == "hotkey":
            self.hotkey_btn.config(text="Press any key...  (click to cancel)")
        else:
            self.hotkey_btn.config(text=f"{self.cfg['hotkey']['label']}   (click to change)")

    # ---------- global key listener ----------
    def start_listener(self):
        def on_press(k):
            kid = key_id(k)
            if kid is None or kid in self._down:
                return
            self._down.add(kid)
            if self.capture:
                self.post("captured", self.capture, kid, key_label(k))
            elif kid == self.cfg["hotkey"]["id"]:
                self.post("hotkey")

        def on_release(k):
            self._down.discard(key_id(k))

        self.listener = keyboard.Listener(on_press=on_press, on_release=on_release)
        self.listener.daemon = True
        self.listener.start()

    def begin_capture(self, target):
        if keyboard is None:
            return
        if self.running:
            self.status.config(text="Stop first, then change this.")
            return
        self.capture = None if self.capture == target else target
        self.update_hotkey_button()
        self.on_capture_changed()
        if self.capture:
            self.status.config(text="Press the key you want to use now...")
        else:
            self.status.config(text="")
        self.focus_set()

    def on_capture_changed(self):  # subclasses update their own button
        pass

    def finish_capture(self, target, kid, label):
        self.capture = None
        if target == "hotkey":
            if not self.hotkey_allowed(kid):
                self.status.config(text="That key is already the key being pressed. Pick a different hotkey.")
            else:
                self.cfg["hotkey"] = {"id": kid, "label": label}
                self.status.config(text=f"Hotkey set to {label}.")
        else:
            self.apply_captured_key(kid, label)
        self.update_hotkey_button()
        self.on_capture_changed()

    def hotkey_allowed(self, kid):
        return True

    def apply_captured_key(self, kid, label):
        pass

    # ---------- start / stop ----------
    def toggle(self):
        if self.running:
            self.stop()
        else:
            self.start()

    def read_settings(self):
        """Validate the form. Returns a settings dict or raises ValueError(message)."""
        interval = interval_seconds(self.interval_var.get(), self.unit_var.get())
        if interval is None:
            raise ValueError("The interval must be a number above 0.")
        jitter = parse_number(self.jitter_var.get())
        if jitter is None or jitter < 0 or jitter > 100:
            raise ValueError("'Randomize by' must be a number from 0 to 100.")
        delay = parse_number(self.delay_var.get())
        if delay is None or delay < 0:
            raise ValueError("The start delay must be 0 or more seconds.")
        limit = parse_number(self.limit_var.get())
        if limit is None or limit < 0 or int(limit) != limit:
            raise ValueError("'Stop after' must be a whole number (0 = never).")
        s = {"interval": interval, "jitter": jitter, "delay": delay, "limit": int(limit)}
        s.update(self.read_action_settings())
        return s

    def read_action_settings(self):
        return {}

    def collect_config(self):
        c = dict(self.cfg)
        c.update({"interval": self.interval_var.get(), "unit": self.unit_var.get(),
                  "jitter": self.jitter_var.get(), "delay": self.delay_var.get(),
                  "limit": self.limit_var.get()})
        c.update(self.collect_action_config())
        return c

    def collect_action_config(self):
        return {}

    def start(self):
        if self.running or (self.worker and self.worker.is_alive()):
            return
        try:
            settings = self.read_settings()
        except ValueError as e:
            self.status.config(text=str(e))
            return
        self.cfg = self.collect_config()
        save_config({self.CONFIG_KEY: self.cfg})
        self.capture = None
        self.update_hotkey_button()
        self.on_capture_changed()
        self.count = 0
        self.stop_event.clear()
        self.running = True
        self.set_running_ui(True)
        self.worker = threading.Thread(target=self._run, args=(settings,), daemon=True)
        self.worker.start()

    def stop(self):
        self.stop_event.set()

    def _run(self, s):
        reason = "stopped"
        try:
            if s["delay"] > 0 and not wait_until(self.stop_event, time.perf_counter() + s["delay"]):
                return
            self.setup(s)
            try:
                if s.get("hold"):
                    self.stop_event.wait()
                else:
                    due = time.perf_counter()
                    while not self.stop_event.is_set():
                        self.step(s)
                        self.count += 1
                        if s["limit"] and self.count >= s["limit"]:
                            reason = "limit"
                            break
                        due += next_delay(s["interval"], s["jitter"])
                        now = time.perf_counter()
                        if due < now - 0.25:        # fell far behind (PC busy): don't burst to catch up
                            due = now
                        if not wait_until(self.stop_event, due):
                            break
            finally:
                self.teardown(s)
        except Exception as e:                      # noqa: BLE001 - report anything from the OS layer
            reason = f"error: {e}"
        finally:
            self.post("stopped", reason)

    def setup(self, s):
        pass

    def step(self, s):
        pass

    def teardown(self, s):
        pass

    # ---------- display ----------
    def set_running_ui(self, running):
        self.start_btn.config(text="Stop" if running else "Start")
        self.hotkey_btn.config(state="disabled" if running else "normal")
        self.set_action_enabled(not running)
        self.refresh_status()

    def set_action_enabled(self, enabled):
        pass

    def refresh_status(self):
        if not self.alive:
            return
        try:
            if self.running:
                text, color = "Running", "#16a34a"
                self.count_lbl.config(text=f"{self.count} {self.NOUN if self.count == 1 else self.PLURAL}")
            else:
                text, color = "Stopped", (self.pal["fg"] if self.pal else "#1f2328")
                if self.count:
                    self.count_lbl.config(text=f"{self.count} {self.NOUN if self.count == 1 else self.PLURAL} sent")
            self.status_lbl.config(text=text, fg=color)
            self._status_after = self.after(150, self.refresh_status)
        except tk.TclError:
            pass

    def handle_message(self, msg):
        kind = msg[0]
        if kind == "hotkey":
            self.toggle()
        elif kind == "captured":
            if self.capture == msg[1]:
                self.finish_capture(msg[1], msg[2], msg[3])
        elif kind == "stopped":
            self.running = False
            self.set_running_ui(False)
            why = msg[1]
            if why.startswith("error"):
                self.status.config(text="Something went wrong: " + why[7:])
            elif why == "limit":
                self.status.config(text=f"Finished: sent {self.count} {self.NOUN if self.count == 1 else self.PLURAL} as requested.")
            else:
                self.status.config(text="Stopped.")

    def destroy(self):
        self.stop_event.set()
        if self._status_after:
            try:
                self.after_cancel(self._status_after)
            except tk.TclError:
                pass
        if self.listener is not None:
            try:
                self.listener.stop()
            except Exception:                       # noqa: BLE001
                pass
        if self.worker is not None:
            self.worker.join(timeout=1.0)           # lets a held key be released
        super().destroy()


# ===================================== auto clicker ====================================
class AutoClickerTool(AutoTool):
    TITLE = "Auto Clicker"
    CONFIG_KEY = "autoclicker"
    NOUN = "click"
    ACTION_TITLE = "What to click"
    DEFAULTS = {"button": "left", "double": False}
    BLURB = ("Clicks the mouse again and again wherever your cursor is. Press the hotkey (or the Start "
             "button) to begin, and the hotkey again to stop.")
    TABS = [("clicker", "Auto clicker"), ("recorder", "Click recorder")]

    def ui_root(self):
        return self.click_tab

    def hotkey_allowed(self, kid):
        rec = getattr(self, "recorder", None)
        return not (rec is not None and kid in rec.hotkey_ids())

    def build_ui(self):
        self.nb = ttk.Notebook(self.body)
        self.nb.pack(fill="both", expand=True, padx=4, pady=(4, 0))
        self.click_tab = tk.Frame(self.nb)
        self.rec_tab = tk.Frame(self.nb)
        self.nb.add(self.click_tab, text="Auto clicker")
        self.nb.add(self.rec_tab, text="Click recorder")
        super().build_ui()
        from toolbox_app.tools.macro_panel import ClickPanel
        self.recorder = ClickPanel(self.rec_tab, self)
        self.recorder.pack(fill="both", expand=True)
        self.register_tabs(self.nb, [("clicker", self.click_tab), ("recorder", self.rec_tab)])

    def handle_message(self, msg):
        if msg and str(msg[0]).startswith("mc_"):
            self.recorder.handle_message(msg)
        else:
            super().handle_message(msg)

    def destroy(self):
        recorder = getattr(self, "recorder", None)
        if recorder is not None:
            recorder.shutdown()
        super().destroy()

    def build_action(self, box):
        g = tk.Frame(box)
        g.pack(fill="x", padx=10, pady=10)
        tk.Label(g, text="Mouse button:").grid(row=0, column=0, sticky="w")
        self.button_var = tk.StringVar(value=self.cfg["button"] if self.cfg["button"] in ("left", "right", "middle")
                                       else "left")
        self.action_widgets = []
        for i, (text, val) in enumerate((("Left", "left"), ("Right", "right"), ("Middle", "middle"))):
            rb = tk.Radiobutton(g, text=text, variable=self.button_var, value=val)
            rb.grid(row=0, column=i + 1, padx=(12, 0), sticky="w")
            self.action_widgets.append(rb)
        tk.Label(g, text="Click type:").grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.double_var = tk.BooleanVar(value=bool(self.cfg["double"]))
        for i, (text, val) in enumerate((("Single click", False), ("Double click", True))):
            rb = tk.Radiobutton(g, text=text, variable=self.double_var, value=val)
            rb.grid(row=1, column=i + 1, padx=(12, 0), pady=(8, 0), sticky="w", columnspan=1)
            self.action_widgets.append(rb)

    def set_action_enabled(self, enabled):
        for w in self.action_widgets:
            w.config(state="normal" if enabled else "disabled")

    def read_action_settings(self):
        return {"button": self.button_var.get(), "double": bool(self.double_var.get())}

    def collect_action_config(self):
        return {"button": self.button_var.get(), "double": bool(self.double_var.get())}

    def setup(self, s):
        self._mouse = mouse.Controller()
        self._btn = {"left": mouse.Button.left, "right": mouse.Button.right,
                     "middle": mouse.Button.middle}[s["button"]]

    def step(self, s):
        self._mouse.click(self._btn, 2 if s["double"] else 1)


# =================================== auto key presser ==================================
class AutoKeyTool(AutoTool):
    TITLE = "Auto Key Presser"
    CONFIG_KEY = "autokey"
    NOUN = "press"
    PLURAL = "presses"
    ACTION_TITLE = "What to press"
    DEFAULTS = {"interval": "500", "key": {"id": "", "label": ""}, "hold": False}
    BLURB = ("Presses one key again and again in whichever window is active. Press the hotkey (or the Start "
             "button) to begin, and the hotkey again to stop.")
    TABS = [("presser", "Key presser"), ("macros", "Macros")]

    def ui_root(self):
        return self.press_tab

    def build_ui(self):
        self.nb = ttk.Notebook(self.body)
        self.nb.pack(fill="both", expand=True, padx=4, pady=(4, 0))
        self.press_tab = tk.Frame(self.nb)
        self.macro_tab = tk.Frame(self.nb)
        self.nb.add(self.press_tab, text="Key presser")
        self.nb.add(self.macro_tab, text="Macros")
        super().build_ui()
        from toolbox_app.tools.macro_panel import MacroPanel
        self.macros = MacroPanel(self.macro_tab, self)
        self.macros.pack(fill="both", expand=True)
        self.register_tabs(self.nb, [("presser", self.press_tab), ("macros", self.macro_tab)])

    def handle_message(self, msg):
        if msg and str(msg[0]).startswith("mc_"):
            self.macros.handle_message(msg)
        else:
            super().handle_message(msg)

    def destroy(self):
        macros = getattr(self, "macros", None)
        if macros is not None:
            macros.shutdown()
        super().destroy()

    def build_action(self, box):
        g = tk.Frame(box)
        g.pack(fill="x", padx=10, pady=10)
        tk.Label(g, text="Key to press:").grid(row=0, column=0, sticky="w")
        self.key_btn = tk.Button(g, width=28, command=lambda: self.begin_capture("key"))
        self.key_btn.grid(row=0, column=1, padx=(8, 0))
        self.hold_var = tk.BooleanVar(value=bool(self.cfg["hold"]))
        self.hold_check = tk.Checkbutton(
            g, text="Hold the key down the whole time instead of tapping it (the interval is ignored)",
            variable=self.hold_var)
        self.hold_check.grid(row=1, column=0, columnspan=3, sticky="w", pady=(8, 0))
        self.update_key_button()

    def update_key_button(self):
        if self.capture == "key":
            self.key_btn.config(text="Press any key...  (click to cancel)")
        elif self.cfg["key"]["id"]:
            self.key_btn.config(text=f"{self.cfg['key']['label']}   (click to change)")
        else:
            self.key_btn.config(text="Click here, then press a key")

    def on_capture_changed(self):
        self.update_key_button()

    def hotkey_allowed(self, kid):
        macros = getattr(self, "macros", None)
        return kid != self.cfg["key"]["id"] and not (macros is not None and kid in macros.hotkey_ids())

    def apply_captured_key(self, kid, label):
        macros = getattr(self, "macros", None)
        if kid == self.cfg["hotkey"]["id"]:
            self.status.config(text="That's your start/stop hotkey. Pick a different key to press "
                                    "(or change the hotkey first).")
        elif macros is not None and kid in macros.hotkey_ids():
            self.status.config(text="That key is a hotkey of the Macros tab. Pick a different key to press.")
        else:
            self.cfg["key"] = {"id": kid, "label": label}
            self.status.config(text=f"Will press {label}.")

    def set_action_enabled(self, enabled):
        st = "normal" if enabled else "disabled"
        self.key_btn.config(state=st)
        self.hold_check.config(state=st)

    def read_action_settings(self):
        kid = self.cfg["key"]["id"]
        if not kid:
            raise ValueError("Choose a key to press first (click the key button, then press a key).")
        if kid == self.cfg["hotkey"]["id"]:
            raise ValueError("The key to press can't be the same as the start/stop hotkey.")
        return {"key": kid, "hold": bool(self.hold_var.get())}

    def collect_action_config(self):
        return {"hold": bool(self.hold_var.get())}

    def setup(self, s):
        self._kb = keyboard.Controller()
        self._key = key_from_id(s["key"])
        if s["hold"]:
            self._kb.press(self._key)
            self._holding = True

    def step(self, s):
        self._kb.press(self._key)
        self._kb.release(self._key)

    def teardown(self, s):
        if getattr(self, "_holding", False):
            self._holding = False
            try:
                self._kb.release(self._key)
            except Exception:                       # noqa: BLE001
                pass
