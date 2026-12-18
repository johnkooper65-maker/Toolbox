"""The quick launcher: press Alt + Shift + T in ANY program and a small search bar drops down (like Alt + Space in Windows).
Type a tool's name and press Enter to open it, type a sum ("12*(3+4)"), a conversion ("5 kg to lb", "20 c in f", "100 usd to eur")
or a command ("settings", "menu", "quit") and Enter copies the answer / does it.

Plain Python first (the search, the conversions, the shortcut text) so it is testable without a screen; then the bar itself, and
`QuickKeys` which watches the keyboard (pynput, the same library the Soundboard uses) and tells the Toolbox the shortcut was pressed."""
import re
import sys
import tkinter as tk

from toolbox_app import calc_engine as ce, soundboard_keys as sk

SETTING_ON = "quick_on"
SETTING_COMBO = "quick_combo"
DEFAULT_COMBO = {"id": "alt+shift|vk:84", "label": "Alt+Shift+T"}
MAX_ROWS = 7


# ================================================================================================ the shortcut
def clean_combo(raw):
    """A saved shortcut made safe: {"id", "label"}, or the default. It needs at least one modifier (a bare letter would steal typing everywhere)."""
    if isinstance(raw, dict) and isinstance(raw.get("id"), str) and "|" in raw["id"]:
        mods, _bar, key = raw["id"].partition("|")
        if mods and key and all(m in sk.MODS for m in mods.split("+")):
            return {"id": raw["id"], "label": str(raw.get("label") or raw["id"])[:40]}
    return dict(DEFAULT_COMBO)


def combo_from_tk(keysym, state):
    """The shortcut made by a Tk key event (used by Settings while you press the new shortcut): ({"id", "label"} or None while only modifiers are held)."""
    ks = str(keysym)
    if ks in ("Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R", "Meta_L", "Meta_R", "Super_L", "Super_R", "ISO_Level3_Shift"):
        return None
    mods = []
    if state & 0x4:
        mods.append("ctrl")
    if state & 0x20000 or state & 0x8:                       # Alt (Windows reports it as 0x20000)
        mods.append("alt")
    if state & 0x1:
        mods.append("shift")
    if not mods:
        return None
    if re.fullmatch(r"[Ff](\d{1,2})", ks):
        key, label = "key:" + ks.lower(), ks.upper()
    elif ks.lower() == "space":
        key, label = "key:space", "Space"
    elif len(ks) == 1 and ks.isalnum():
        key, label = "vk:%d" % ord(ks.upper()), ks.upper()
    else:
        return None
    ordered = [m for m in sk.MODS if m in mods]
    return {"id": sk.combo_id(ordered, key), "label": sk.combo_label(ordered, label)}


class QuickKeys:
    """Watches the keyboard for the quick-launcher shortcut. `on_fire` is called from another thread, so it only puts a request on the queue."""

    def __init__(self, on_fire):
        self.on_fire = on_fire
        self.tracker = sk.ComboTracker(self._pressed)
        self.keys = sk.GlobalKeys(self.tracker)
        self.combo = dict(DEFAULT_COMBO)
        self.running = False
        self.fired = 0
        self.apply(self.combo)

    def apply(self, combo):
        self.combo = clean_combo(combo)
        self.tracker.binds = {"quick": {"id": self.combo["id"], "label": self.combo["label"]}}

    def _pressed(self, _sid):
        self.fired += 1
        try:
            self.on_fire()
        except Exception:                                    # noqa: BLE001 - the keyboard thread must go on
            pass

    def _swallow(self, kid, down):
        """Windows: the key that completes the shortcut (the T) is used up here, so the program underneath doesn't get an Alt+T."""
        mods, _bar, key = self.combo["id"].partition("|")
        if kid != key:
            return False
        if down:
            if sk.combo_id(self.tracker.mods, kid) != self.combo["id"]:
                return False
            self._eaten = True
            self.tracker.press("key", kid, self.combo["label"].split("+")[-1])
            return True
        if getattr(self, "_eaten", False):
            self._eaten = False
            self.tracker.release("key", kid)
            return True
        return False

    def start(self):
        if self.running:
            return True
        self.keys.swallow = self._swallow
        self.running = self.keys.start()
        return self.running

    def stop(self):
        self.keys.stop()
        self.running = False

    @staticmethod
    def available():
        return sk.GlobalKeys.available()


# ================================================================================================ the search
_EXTRA_UNITS = {
    "meter": "m", "meters": "m", "metre": "m", "metres": "m", "kilometer": "km", "kilometers": "km", "kilometre": "km", "kilometres": "km",
    "kms": "km", "miles": "mi", "mile": "mi", "feet": "ft", "foot": "ft", "inch": "in", "inches": "in", "yard": "yd", "yards": "yd",
    "pound": "lb", "pounds": "lb", "lbs": "lb", "kilo": "kg", "kilos": "kg", "kilogram": "kg", "kilograms": "kg", "gram": "g", "grams": "g",
    "ounce": "oz", "ounces": "oz", "liter": "l", "liters": "l", "litre": "l", "litres": "l", "gallon": "gal", "gallons": "gal",
    "kph": "kmh", "km/h": "kmh", "kmph": "kmh", "mph": "mph", "celsius": "c", "fahrenheit": "f", "kelvin": "k", "°c": "c", "°f": "f",
    "hour": "h", "hours": "h", "hr": "h", "hrs": "h", "minute": "min", "minutes": "min", "second": "s", "seconds": "s", "sec": "s", "day": "d", "days": "d",
    "gigabyte": "gb", "gigabytes": "gb", "megabyte": "mb", "megabytes": "mb", "kilobyte": "kb", "kilobytes": "kb", "terabyte": "tb", "terabytes": "tb",
    "degree": "deg", "degrees": "deg", "radian": "rad", "radians": "rad", "sqm": "m2", "sqft": "ft2",
}
_CURRENCY_WORDS = {"dollar": "USD", "dollars": "USD", "euro": "EUR", "euros": "EUR", "pound sterling": "GBP", "yen": "JPY", "$": "USD", "€": "EUR", "£": "GBP", "¥": "JPY",
                   "bucks": "USD"}
_UNIT_INDEX = None


def _unit_index():
    global _UNIT_INDEX
    if _UNIT_INDEX is None:
        idx = {}
        for cat, table in ce.UNITS.items():
            for uid, (name, symbol, _f) in table.items():
                for key in {uid.lower(), name.lower(), symbol.lower()}:
                    idx.setdefault(key, []).append((cat, uid))
        for word, uid in _EXTRA_UNITS.items():
            for cat, table in ce.UNITS.items():
                if uid in table:
                    idx.setdefault(word, [])
                    if (cat, uid) not in idx[word]:
                        idx[word].append((cat, uid))
        _UNIT_INDEX = idx
    return _UNIT_INDEX


def _find_unit(word):
    w = word.strip().lower().rstrip(".")
    idx = _unit_index()
    if w in idx:
        return idx[w]
    if w.endswith("es") and w[:-2] in idx:
        return idx[w[:-2]]
    if w.endswith("s") and w[:-1] in idx:
        return idx[w[:-1]]
    return []


_NUM = r"(-?\d[\d.,]*(?:e[+-]?\d+)?)"
_CONV = re.compile(r"^\s*" + _NUM + r"\s*([^\d\s].*?)\s+(?:to|in|into|as|->|=|>)\s+([^\d\s].*?)\s*$", re.I)
_CONV_TIGHT = re.compile(r"^\s*" + _NUM + r"\s*([^\d\s].*?)\s*->\s*([^\d\s].*?)\s*$", re.I)
_ALONE = re.compile(r"^\s*" + _NUM + r"\s*([^\d\s+*/^()=-].*?)\s*$", re.I)


def _num(text):
    t = text.strip()
    if t.count(",") == 1 and "." not in t:
        t = t.replace(",", ".")
    else:
        t = t.replace(",", "")
    return float(t)


def convert_text(query, rates=None):
    """Answers a typed conversion ("5 kg to lb", "100 usd to eur", "20c in f", "10 km"): a list of (title, copy text, subtitle), or []."""
    m = _CONV.match(query) or _CONV_TIGHT.match(query)
    try:
        if m:
            value = _num(m.group(1))
            src_word, dst_word = m.group(2), m.group(3)
            a, b = src_word.strip().upper(), dst_word.strip().upper()
            a = _CURRENCY_WORDS.get(src_word.strip().lower(), a)
            b = _CURRENCY_WORDS.get(dst_word.strip().lower(), b)
            if rates is not None and a in rates.rates and b in rates.rates and len(a) == 3 and len(b) == 3 and not (_find_unit(src_word) and _find_unit(dst_word)):
                out = rates.convert(value, a, b)
                return [("%s %s = %s %s" % (ce.format_number(value), a, ce.format_number(round(out, 4)), b), ce.format_number(round(out, 4)),
                         "Currency - " + rates.status().split(".")[0])]
            su, du = _find_unit(src_word), _find_unit(dst_word)
            for cat, s in su:
                for cat2, d in du:
                    if cat == cat2:
                        out = ce.convert(value, cat, s, d)
                        sym_s, sym_d = ce.UNITS[cat][s][1], ce.UNITS[cat][d][1]
                        text = ce.format_number(out, 8)
                        return [("%s %s = %s %s" % (ce.format_number(value), sym_s, text, sym_d), text, "%s converter" % cat)]
            return []
        m = _ALONE.match(query)
        if m:
            value, word = _num(m.group(1)), m.group(2)
            code = _CURRENCY_WORDS.get(word.strip().lower(), word.strip().upper())
            if rates is not None and len(code) == 3 and code in rates.rates and not _find_unit(word):
                outs = []
                for dst in ("EUR", "USD", "GBP"):
                    if dst != code:
                        v = ce.format_number(round(rates.convert(value, code, dst), 4))
                        outs.append(("%s %s = %s %s" % (ce.format_number(value), code, v, dst), v, "Currency"))
                return outs[:2]
            for cat, s in _find_unit(word):
                pair = ce.COMMON_PAIRS.get(cat)
                if not pair:
                    continue
                d = pair[1] if s == pair[0] else pair[0]
                if d == s or d not in ce.UNITS[cat]:
                    continue
                out = ce.convert(value, cat, s, d)
                text = ce.format_number(out, 8)
                return [("%s %s = %s %s" % (ce.format_number(value), ce.UNITS[cat][s][1], text, ce.UNITS[cat][d][1]), text, "%s converter" % cat)]
    except (ce.CalcError, ValueError, OverflowError, ZeroDivisionError):
        return []
    return []


def calc_text(query, calc=None):
    """A typed sum: (title, copy text) or None. Needs an operator, a bracket or a function so that a tool name never counts as a sum."""
    q = query.strip()
    if not q or not re.search(r"[\d)]", q) or not re.search(r"[-+*/^%!()×÷√]|\bsqrt\b|\bsin\b|\bcos\b|\btan\b|\blog\b|\bln\b|\bfact\b|\bpi\b", q, re.I):
        return None                                           # a bare number is not a question
    calc = calc or ce.Calculator()
    try:
        calc.vars = {}
        text = calc.calculate(q)
    except (ce.CalcError, ValueError, OverflowError, ZeroDivisionError, RecursionError):
        return None
    return ("%s = %s" % (q, text), text)


def match_score(query, name, extra=""):
    """How well `query` fits a tool: 0 = no, higher = better. Prefix of the name > prefix of a word > inside the name > in the keywords > letters in order."""
    q = query.lower().strip()
    if not q:
        return 0
    n = name.lower()
    if n == q:
        return 100
    if n.startswith(q):
        return 90 - min(len(n) - len(q), 30) * 0.1
    words = re.split(r"[\s/&:-]+", n)
    if any(w.startswith(q) for w in words):
        return 75
    if q in n:
        return 60
    parts = q.split()
    hay = n + " " + extra.lower()
    if len(parts) > 1 and all(p in hay for p in parts):
        return 55
    if q in extra.lower().split() or any(w.startswith(q) for w in extra.lower().split()):
        return 40
    if len(q) >= 3 and q in extra.lower():
        return 30
    if len(q) >= 3:                                              # "vtrim" -> Video trimmer: the letters in order
        pos = 0
        for ch in q:
            pos = n.find(ch, pos)
            if pos < 0:
                return 0
            pos += 1
        return 15
    return 0


COMMANDS = (
    ("settings", "Open the settings", "settings", "settings preferences options setup config"),
    ("menu", "Go to the main menu", "menu", "menu home main back tools"),
    ("stopwatch", "Open the stopwatch", "stopwatch", "stopwatch timer time clock"),
    ("quit", "Close the Toolbox", "quit", "quit exit close stop"),
)


class Search:
    """Turns what was typed into rows. `tools()` gives dicts {"id", "title", "desc", "keywords", "color"} of what can be opened right now."""

    def __init__(self, tools, rates=None, recent=None):
        self.tools = tools
        self.rates = rates
        self.recent = recent or (lambda: [])
        self.calc = ce.Calculator()

    def results(self, query):
        q = (query or "").strip()
        rows = []
        if not q:
            for eid in self.recent()[:MAX_ROWS]:
                t = next((t for t in self.tools() if t["id"] == eid), None)
                if t:
                    rows.append({"kind": "tool", "title": t["title"], "sub": "Recent", "id": eid, "color": t.get("color", "")})
            return rows
        c = calc_text(q, self.calc)
        if c:
            rows.append({"kind": "answer", "title": c[0], "sub": "Answer - Enter copies it", "copy": c[1]})
        for title, text, sub in convert_text(q, self.rates):
            rows.append({"kind": "answer", "title": title, "sub": sub + " - Enter copies it", "copy": text})
        scored = []
        for t in self.tools():
            s = match_score(q, t["title"], t.get("keywords", "") + " " + t.get("desc", ""))
            if s:
                scored.append((-s, t["title"].lower(), t))
        for name, desc, cmd, kw in COMMANDS:
            s = match_score(q, name, kw)
            if s:
                scored.append((-s + .5, name, {"cmd": cmd, "title": name.capitalize() if cmd != "quit" else "Quit Toolbox", "desc": desc}))
        scored.sort(key=lambda x: (x[0], x[1]))
        for _s, _n, t in scored:
            if "cmd" in t:
                rows.append({"kind": "command", "title": t["title"], "sub": t["desc"], "cmd": t["cmd"]})
            else:
                rows.append({"kind": "tool", "title": t["title"], "sub": t.get("desc", "")[:70], "id": t["id"], "color": t.get("color", "")})
        return rows[:MAX_ROWS]


# ================================================================================================ the bar
class QuickBar(tk.Toplevel):
    """The borderless search bar. `pal` is the palette; `actions` is {"open": f(id), "command": f(name), "copy": f(text)}."""
    W = 640
    ROW = 46

    def __init__(self, root, search, pal, actions):
        super().__init__(root)
        self.search, self.pal, self.actions = search, pal, actions
        self.rows, self.sel = [], 0
        self.closed = False
        self.overrideredirect(True)
        try:
            self.attributes("-topmost", True)
        except tk.TclError:
            pass
        self.configure(bg=pal["border"])
        outer = tk.Frame(self, bg=pal["surface"])
        outer.pack(fill="both", expand=True, padx=1, pady=1)
        top = tk.Frame(outer, bg=pal["surface"])
        top.pack(fill="x", padx=14, pady=(12, 8))
        tk.Label(top, text="\u2315", font=("Segoe UI", 18), bg=pal["surface"], fg=pal["muted"]).pack(side="left", padx=(0, 10))
        self.var = tk.StringVar()
        self.entry = tk.Entry(top, textvariable=self.var, font=("Segoe UI", 16), bd=0, relief="flat", bg=pal["surface"], fg=pal["fg"],
                              insertbackground=pal["fg"], highlightthickness=0)
        self.entry.pack(side="left", fill="x", expand=True, ipady=4)
        self.hint = tk.Label(top, text="Esc closes", font=("Segoe UI", 9), bg=pal["surface"], fg=pal["muted"])
        self.hint.pack(side="right")
        self.sep = tk.Frame(outer, height=1, bg=pal["border"])
        self.list = tk.Canvas(outer, width=self.W - 2, height=0, bg=pal["surface"], highlightthickness=0, bd=0)
        self.var.trace_add("write", lambda *a: self.refresh())
        for key, fn in (("<Escape>", lambda e: self.close()), ("<Return>", lambda e: self.run()), ("<KP_Enter>", lambda e: self.run()),
                        ("<Down>", lambda e: self.move(1)), ("<Up>", lambda e: self.move(-1)), ("<Tab>", lambda e: (self.move(1), "break")[1]),
                        ("<Control-n>", lambda e: self.move(1)), ("<Control-p>", lambda e: self.move(-1))):
            self.entry.bind(key, fn)
        self.list.bind("<Button-1>", self.click)
        self.list.bind("<Motion>", self.hover)
        self.bind("<FocusOut>", self._focus_out)
        self.refresh()
        self.place_on_screen()
        self.after(10, self.grab_focus)
        self.fade_in()

    # -- showing
    def place_on_screen(self):
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        h = self.winfo_reqheight()
        self.geometry("%dx%d+%d+%d" % (self.W, h, (sw - self.W) // 2, max(40, int(sh * 0.22))))

    def fade_in(self):
        try:
            self.attributes("-alpha", 0.0)
        except tk.TclError:
            return
        def step(a=0.0):
            if self.closed:
                return
            a = min(1.0, a + 0.2)
            try:
                self.attributes("-alpha", a)
            except tk.TclError:
                return
            if a < 1.0:
                self.after(12, lambda: step(a))
        step()

    def grab_focus(self):
        if self.closed:
            return
        try:
            force_foreground(self)
            self.focus_force()
            self.entry.focus_force()
        except tk.TclError:
            pass

    def _focus_out(self, event):
        if self.closed or event.widget is not self:
            return
        self.after(120, self._check_focus)

    def _check_focus(self):
        if self.closed:
            return
        try:
            f = self.focus_displayof()
        except (tk.TclError, KeyError):
            f = None
        if f is None:
            self.close()

    # -- rows
    def refresh(self):
        self.rows = self.search.results(self.var.get())
        self.sel = 0
        self.draw()

    def draw(self):
        c, p = self.list, self.pal
        n = len(self.rows)
        c.delete("all")
        c.configure(height=n * self.ROW)
        if n:
            self.sep.pack(fill="x")
            self.list.pack(fill="x", pady=(0, 6))
        else:
            self.sep.pack_forget()
            self.list.pack_forget()
        for i, r in enumerate(self.rows):
            y = i * self.ROW
            on = i == self.sel
            if on:
                c.create_rectangle(8, y + 2, self.W - 10, y + self.ROW - 2, fill=p["select"], outline="")
            color = r.get("color") or p["accent"]
            if r["kind"] == "answer":
                color = "#16a34a"
            elif r["kind"] == "command":
                color = "#64748b"
            c.create_rectangle(20, y + 9, 48, y + 37, fill=color, outline="")
            glyph = {"answer": "=", "command": ">"}.get(r["kind"], (r["title"][:1] or "?").upper())
            c.create_text(34, y + 23, text=glyph, fill="#ffffff", font=("Segoe UI", 11, "bold"))
            c.create_text(62, y + 16, text=r["title"], anchor="w", fill=p["fg"], font=("Segoe UI", 11, "bold"))
            c.create_text(62, y + 34, text=r.get("sub", ""), anchor="w", fill=p["muted"], font=("Segoe UI", 9))
        self.place_on_screen()

    def move(self, d):
        if self.rows:
            self.sel = (self.sel + d) % len(self.rows)
            self.draw()
        return "break"

    def row_at(self, y):
        i = int(y // self.ROW)
        return i if 0 <= i < len(self.rows) else None

    def hover(self, event):
        i = self.row_at(event.y)
        if i is not None and i != self.sel:
            self.sel = i
            self.draw()

    def click(self, event):
        i = self.row_at(event.y)
        if i is not None:
            self.sel = i
            self.run()

    # -- doing
    def run(self):
        if not self.rows:
            return
        r = self.rows[self.sel]
        self.close()
        try:
            if r["kind"] == "tool":
                self.actions["open"](r["id"])
            elif r["kind"] == "command":
                self.actions["command"](r["cmd"])
            elif r["kind"] == "answer":
                self.actions["copy"](r["copy"])
        except Exception:                                      # noqa: BLE001 - a failed action must not leave the bar stuck
            pass

    def close(self):
        if self.closed:
            return
        self.closed = True
        try:
            self.destroy()
        except tk.TclError:
            pass


def force_foreground(win):
    """Windows only: bring `win` to the front even though another program has the keyboard (the usual Alt-key trick)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
        user32.keybd_event(0x12, 0, 0, 0)                      # a tap on Alt lets SetForegroundWindow through
        user32.keybd_event(0x12, 0, 2, 0)
        user32.SetForegroundWindow(hwnd)
    except Exception:                                          # noqa: BLE001
        pass
