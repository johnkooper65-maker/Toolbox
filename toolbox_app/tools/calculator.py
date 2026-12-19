"""Calculator: a calculator that understands maths (brackets, powers, functions, percent), a unit converter (with money, from a public feed that needs
no key) and a distance measurer (give it a picture and a scale, then measure on it). The rules are in calc_engine."""
import math
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageDraw, ImageTk

from toolbox_app import calc_engine as ce
from toolbox_app import core
from toolbox_app.core import BaseTool, load_config, save_config

UI = "Segoe UI"
PICTURES = [("Pictures", "*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tif *.tiff"), ("All files", "*.*")]
PREFS_KEY = "calc_prefs"
MAX_ZOOM, MIN_ZOOM = 16.0, 0.02

KEYS = (                                  # (label, text put in the box, kind)
    ("sin", "sin(", "f"), ("cos", "cos(", "f"), ("tan", "tan(", "f"), ("(", "(", "o"), (")", ")", "o"),
    ("asin", "asin(", "f"), ("acos", "acos(", "f"), ("atan", "atan(", "f"), ("π", "pi", "f"), ("e", "e", "f"),
    ("√", "sqrt(", "f"), ("x²", "^2", "f"), ("^", "^", "f"), ("!", "!", "f"), ("%", "%", "f"),
    ("7", "7", "n"), ("8", "8", "n"), ("9", "9", "n"), ("÷", "/", "o"), ("C", "", "c"),
    ("4", "4", "n"), ("5", "5", "n"), ("6", "6", "n"), ("×", "*", "o"), ("⌫", "", "b"),
    ("1", "1", "n"), ("2", "2", "n"), ("3", "3", "n"), ("−", "-", "o"), ("Ans", "ans", "f"),
    ("0", "0", "n"), (".", ".", "n"), ("ln", "ln(", "f"), ("+", "+", "o"), ("=", "", "="),
)


class CalculatorTool(BaseTool):
    TITLE = "Calculator"
    TABS = [("calc", "Calculator"), ("units", "Unit converter"), ("distance", "Distance"), ("dates", "Dates")]
    fetch = staticmethod(ce.http_get)          # tests replace this (the exchange rate feeds)
    rates_path = None                         # None = the Toolbox's data folder
    ask_open = staticmethod(lambda parent: filedialog.askopenfilename(parent=parent, title="Choose a picture", filetypes=PICTURES))

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        prefs = load_config().get(PREFS_KEY, {})
        self.prefs = prefs if isinstance(prefs, dict) else {}
        self.calc = ce.Calculator(degrees=bool(self.prefs.get("degrees", True)))
        path = self.rates_path or str(core.DATA_DIR / "calculator" / "rates.json")
        self.rates = ce.Rates(path, fetch=self._fetch)
        self.rates_busy = False
        nb = ttk.Notebook(self.body)
        nb.pack(fill="both", expand=True, padx=10, pady=10)
        self.notebook = nb
        t_calc, t_units, t_dist, t_dates = tk.Frame(nb), tk.Frame(nb), tk.Frame(nb), tk.Frame(nb)
        nb.add(t_calc, text="  Calculator  ")
        nb.add(t_units, text="  Unit converter  ")
        nb.add(t_dist, text="  Distance  ")
        nb.add(t_dates, text="  Dates  ")
        self.register_tabs(nb, [("calc", t_calc), ("units", t_units), ("distance", t_dist), ("dates", t_dates)])
        self._build_calc(t_calc)
        self._build_units(t_units)
        self._build_distance(t_dist)
        self._build_dates(t_dates)
        self.start_polling()
        self.after(300, self.rates_check)

    def _fetch(self, url):
        return type(self).fetch(url)

    def save_prefs(self):
        cfg = load_config()
        cfg[PREFS_KEY] = self.prefs
        save_config(cfg)

    # ================================================================================== tab 4: dates
    def _build_dates(self, tab):
        """Days between two dates, and a date plus or minus a span. Everything updates while you type."""
        def head(text):
            tk.Label(tab, text=text, font=(UI, 11, "bold"), anchor="w").pack(fill="x", padx=14, pady=(14, 2))

        def date_row(parent, label, var):
            r = tk.Frame(parent)
            r.pack(fill="x", padx=14, pady=3)
            tk.Label(r, text=label, width=14, anchor="w", font=(UI, 10)).pack(side="left")
            e = tk.Entry(r, textvariable=var, width=18, font=(UI, 12))
            e.pack(side="left", ipady=2)
            tk.Button(r, text="Today", command=lambda: var.set(ce.format_iso(ce.parse_date("today")))).pack(side="left", padx=6)
            return e

        today = ce.format_iso(ce.parse_date("today"))
        tk.Label(tab, text="Type a date like 2026-12-19, 19/12/2026 (day first) or 19 Dec 2026. \"today\", \"tomorrow\" and \"yesterday\" work too.",
                 font=(UI, 9), fg="#888888", anchor="w").pack(fill="x", padx=14, pady=(10, 0))
        head("How many days between two dates?")
        self.d_from, self.d_to = tk.StringVar(value=today), tk.StringVar(value=today)
        date_row(tab, "From", self.d_from)
        date_row(tab, "To", self.d_to)
        self.d_last = tk.BooleanVar(value=False)
        tk.Checkbutton(tab, text="Count the last day too", variable=self.d_last, anchor="w", command=self.dates_now).pack(fill="x", padx=14)
        self.d_diff_out = tk.Label(tab, text="", font=(UI, 13), anchor="w", justify="left", wraplength=760)
        self.d_diff_out.pack(fill="x", padx=14, pady=(4, 0))
        head("What date is it after (or before) a while?")
        self.d_start = tk.StringVar(value=today)
        date_row(tab, "Start", self.d_start)
        r = tk.Frame(tab)
        r.pack(fill="x", padx=14, pady=3)
        self.d_sub = tk.StringVar(value="add")
        tk.Radiobutton(r, text="Add", variable=self.d_sub, value="add", command=self.dates_now).pack(side="left")
        tk.Radiobutton(r, text="Subtract", variable=self.d_sub, value="sub", command=self.dates_now).pack(side="left", padx=(0, 12))
        self.d_amt = {}
        for key, label in (("years", "years"), ("months", "months"), ("weeks", "weeks"), ("days", "days")):
            v = tk.StringVar(value="0" if key != "days" else "30")
            self.d_amt[key] = v
            tk.Spinbox(r, from_=0, to=100000, width=7, textvariable=v, command=self.dates_now, font=(UI, 11)).pack(side="left")
            tk.Label(r, text=label).pack(side="left", padx=(2, 10))
            v.trace_add("write", lambda *a: self.dates_now())
        self.d_work = tk.BooleanVar(value=False)
        tk.Checkbutton(tab, text="Count work days only (skip Saturdays and Sundays) for the weeks and days", variable=self.d_work,
                       anchor="w", command=self.dates_now).pack(fill="x", padx=14)
        self.d_add_out = tk.Label(tab, text="", font=(UI, 13), anchor="w", justify="left", wraplength=760)
        self.d_add_out.pack(fill="x", padx=14, pady=(4, 0))
        for v in (self.d_from, self.d_to, self.d_start):
            v.trace_add("write", lambda *a: self.dates_now())
        self.dates_now()

    def dates_now(self):
        """Work out both answers from what is typed (a mistake is explained in place of the answer)."""
        try:
            a, b = ce.parse_date(self.d_from.get()), ce.parse_date(self.d_to.get())
            self.d_diff_out.config(text="\n".join(ce.describe_diff(ce.date_diff(a, b, self.d_last.get()))), fg=self._fg())
        except ce.CalcError as e:
            self.d_diff_out.config(text=str(e), fg="#c0392b")
        try:
            start = ce.parse_date(self.d_start.get())
            amounts = {}
            for k, v in self.d_amt.items():
                txt = (v.get() or "0").strip()
                if not txt.isdigit():
                    raise ce.CalcError("The %s must be a whole number (0 or more)." % k)
                amounts[k] = int(txt)
            end = ce.date_add(start, subtract=self.d_sub.get() == "sub", business=self.d_work.get(), **amounts)
            self.d_add_out.config(text=ce.format_date(end), fg=self._fg())
        except ce.CalcError as e:
            self.d_add_out.config(text=str(e), fg="#c0392b")

    def _fg(self):
        """The normal text colour of the person's theme (an error shows red, then the colour goes back)."""
        from toolbox_app import theme
        pal = theme.LAST_PAL
        return pal["fg"] if pal and "fg" in pal else self.d_diff_out.master.winfo_toplevel().option_get("foreground", "Label") or "#000000"

    # ================================================================================== tab 1: the calculator
    def _build_calc(self, tab):
        left = tk.Frame(tab)
        left.pack(side="left", fill="both", expand=True, padx=(12, 6), pady=12)
        self.expr = tk.StringVar()
        self.entry = tk.Entry(left, textvariable=self.expr, font=(UI, 20), justify="right")
        self.entry.pack(fill="x", ipady=6)
        self.entry.bind("<Return>", lambda e: self.equals())
        self.entry.bind("<KP_Enter>", lambda e: self.equals())
        self.entry.bind("<Escape>", lambda e: self.clear())
        self.entry.bind("<Up>", lambda e: self.recall(-1))
        self.entry.bind("<Down>", lambda e: self.recall(1))
        self.expr.trace_add("write", lambda *a: self.preview())
        self.result = tk.Label(left, text="0", font=(UI, 28, "bold"), anchor="e")
        self.result.pack(fill="x", pady=(6, 0))
        self.note = tk.Label(left, text="", font=(UI, 10), anchor="e", fg="#888888")
        self.note.pack(fill="x")
        mode = tk.Frame(left)
        mode.pack(fill="x", pady=(2, 6))
        self.deg_var = tk.StringVar(value="deg" if self.calc.degrees else "rad")
        for text, val in (("Degrees", "deg"), ("Radians", "rad")):
            tk.Radiobutton(mode, text=text, value=val, variable=self.deg_var, command=self.angle_mode).pack(side="left", padx=(0, 10))
        tk.Label(mode, text="Try: 2(3+4)^2, 200+10%, sin(30), sqrt 2, 5!, x=4 then x*3", fg="#888888", font=(UI, 9)).pack(side="right")
        pad = tk.Frame(left)
        pad.pack(fill="both", expand=True)
        self.key_buttons = {}
        for i, (label, text, kind) in enumerate(KEYS):
            b = tk.Button(pad, text=label, font=(UI, 12, "bold" if kind in ("n", "=") else "normal"), width=5,
                          command=lambda l=label, t=text, k=kind: self.key(l, t, k))
            b.grid(row=i // 5, column=i % 5, sticky="nsew", padx=2, pady=2, ipady=4)
            self.key_buttons[label] = b
        for c in range(5):
            pad.columnconfigure(c, weight=1)
        right = tk.Frame(tab, width=250)
        right.pack(side="right", fill="y", padx=(6, 12), pady=12)
        right.pack_propagate(False)
        hdr = tk.Frame(right)
        hdr.pack(fill="x")
        tk.Label(hdr, text="History", font=(UI, 10, "bold")).pack(side="left")
        tk.Button(hdr, text="Clear", font=(UI, 9), command=self.clear_history).pack(side="right")
        self.history = tk.Listbox(right, activestyle="none", font=(UI, 10), exportselection=False)
        self.history.pack(fill="both", expand=True, pady=(6, 0))
        self.history.bind("<Double-Button-1>", self.history_pick)
        tk.Label(right, text="Double-click a line to use its answer.", fg="#888888", font=(UI, 9), wraplength=230, justify="left").pack(anchor="w", pady=(4, 0))
        self._recall = None

    def insert(self, text):
        if not text:
            return
        try:
            self.entry.insert(self.entry.index(tk.INSERT), text)
        except tk.TclError:
            self.expr.set(self.expr.get() + text)

    def key(self, label, text, kind):
        if kind == "c":
            self.clear()
        elif kind == "b":
            s = self.expr.get()
            pos = self.entry.index(tk.INSERT)
            if pos > 0:
                self.expr.set(s[:pos - 1] + s[pos:])
                self.entry.icursor(pos - 1)
        elif kind == "=":
            self.equals()
        else:
            self.insert(text)
        try:
            self.entry.focus_set()
        except tk.TclError:
            pass

    def clear(self):
        self.expr.set("")
        self.result.config(text="0")
        self.note.config(text="")

    def angle_mode(self):
        self.calc.degrees = self.deg_var.get() == "deg"
        self.calc.funcs = self.calc._table()
        self.prefs["degrees"] = self.calc.degrees
        self.save_prefs()
        self.preview()

    def preview(self):
        """The answer as it is typed (greyed note under the big number); errors only show when = is pressed."""
        text = self.expr.get().strip()
        if not text:
            self.note.config(text="")
            return
        try:
            saved = (self.calc.ans, dict(self.calc.vars))
            self.calc._pct = False
            value = self.calc.evaluate(text)
            self.calc.ans, self.calc.vars = saved
            self.note.config(text="= " + ce.format_number(value))
        except ce.CalcError:
            self.note.config(text="")
        except RecursionError:
            self.note.config(text="")

    def equals(self):
        text = self.expr.get().strip()
        if not text:
            return None
        try:
            shown = self.calc.calculate(text)
        except ce.CalcError as e:
            self.result.config(text="?")
            self.note.config(text=str(e))
            return None
        except RecursionError:
            self.result.config(text="?")
            self.note.config(text="That is too complicated.")
            return None
        self.result.config(text=shown)
        self.note.config(text=text + " =")
        self.history.insert(0, "%s = %s" % (text, shown))
        self._recall = None
        self.expr.set(shown)
        self.entry.icursor(tk.END)
        self.entry.select_range(0, tk.END)
        return shown

    def recall(self, step):
        items = [h[0] for h in reversed(self.calc.history)]
        if not items:
            return
        self._recall = 0 if self._recall is None and step < 0 else (self._recall or 0) + (1 if step < 0 and self._recall is not None else step)
        self._recall = max(0, min(len(items) - 1, self._recall))
        self.expr.set(items[self._recall])
        self.entry.icursor(tk.END)

    def clear_history(self):
        self.history.delete(0, tk.END)
        self.calc.history.clear()

    def history_pick(self, event=None):
        sel = self.history.curselection()
        if sel:
            line = self.history.get(sel[0])
            self.insert(line.rsplit("= ", 1)[-1])

    # ================================================================================== tab 2: units and money
    def _build_units(self, tab):
        top = tk.Frame(tab)
        top.pack(fill="x", padx=14, pady=(14, 4))
        tk.Label(top, text="Convert", font=(UI, 10, "bold")).pack(side="left")
        self.cat_var = tk.StringVar(value=self.prefs.get("category", "Length") if self.prefs.get("category") in ce.CATEGORIES else "Length")
        self.cat_box = ttk.Combobox(top, textvariable=self.cat_var, values=list(ce.CATEGORIES), state="readonly", width=14)
        self.cat_box.pack(side="left", padx=8)
        self.cat_box.bind("<<ComboboxSelected>>", lambda e: self.category_changed())
        row = tk.Frame(tab)
        row.pack(fill="x", padx=14, pady=8)
        self.val_var = tk.StringVar(value="1")
        self.val_entry = tk.Entry(row, textvariable=self.val_var, font=(UI, 18), width=12, justify="right")
        self.val_entry.pack(side="left", ipady=4)
        self.from_var, self.to_var = tk.StringVar(), tk.StringVar()
        self.from_box = ttk.Combobox(row, textvariable=self.from_var, state="readonly", width=26)
        self.from_box.pack(side="left", padx=8)
        tk.Button(row, text="⇄", font=(UI, 14, "bold"), command=self.swap_units, width=3).pack(side="left")
        self.to_box = ttk.Combobox(row, textvariable=self.to_var, state="readonly", width=26)
        self.to_box.pack(side="left", padx=8)
        for w in (self.from_box, self.to_box):
            w.bind("<<ComboboxSelected>>", lambda e: self.convert_now())
        self.val_var.trace_add("write", lambda *a: self.convert_now())
        self.unit_result = tk.Label(tab, text="", font=(UI, 24, "bold"), anchor="w")
        self.unit_result.pack(fill="x", padx=14, pady=(8, 0))
        self.unit_note = tk.Label(tab, text="", font=(UI, 10), anchor="w", fg="#888888", justify="left", wraplength=760)
        self.unit_note.pack(fill="x", padx=14)
        money = tk.Frame(tab)
        money.pack(fill="x", padx=14, pady=(2, 0))
        self.rate_label = tk.Label(money, text="", font=(UI, 9), fg="#888888", anchor="w", justify="left", wraplength=640)
        self.rate_label.pack(side="left")
        self.rate_btn = tk.Button(money, text="Refresh rates", command=lambda: self.rates_check(force=True))
        tk.Label(tab, text="Everything in one go", font=(UI, 10, "bold"), anchor="w").pack(fill="x", padx=14, pady=(12, 2))
        self.all_list = tk.Listbox(tab, height=9, activestyle="none", font=(UI, 10), exportselection=False)
        self.all_list.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        self.unit_ids = []
        self.fill_units(first=True)

    def codes_or_units(self):
        cat = self.cat_var.get()
        if cat == "Currency":
            codes = self.rates.codes()
            return codes, [ce.currency_label(c) for c in codes]
        ids = list(ce.UNITS[cat])
        return ids, [ce.unit_label(cat, u) for u in ids]

    def fill_units(self, first=False):
        cat = self.cat_var.get()
        ids, labels = self.codes_or_units()
        self.unit_ids = ids
        self.from_box.config(values=labels)
        self.to_box.config(values=labels)
        saved = self.prefs.get("pairs", {}) if isinstance(self.prefs.get("pairs"), dict) else {}
        pair = saved.get(cat) if isinstance(saved.get(cat), list) and len(saved.get(cat)) == 2 else None
        if cat == "Currency":
            pair = pair or ["EUR", "USD"]
        else:
            pair = pair or list(ce.COMMON_PAIRS[cat])
        a, b = (pair[0] if pair[0] in ids else ids[0]), (pair[1] if pair[1] in ids else ids[min(1, len(ids) - 1)])
        self.from_var.set(labels[ids.index(a)])
        self.to_var.set(labels[ids.index(b)])
        if cat == "Currency":
            if not self.rate_btn.winfo_manager():
                self.rate_btn.pack(side="right")
        elif self.rate_btn.winfo_manager():
            self.rate_btn.pack_forget()
        self.rate_label.config(text=self.rates.status() if cat == "Currency" else "")
        self.convert_now()

    def category_changed(self):
        self.prefs["category"] = self.cat_var.get()
        self.save_prefs()
        self.fill_units()

    def _selected(self, var):
        labels = list(self.from_box.cget("values"))
        text = var.get()
        return self.unit_ids[labels.index(text)] if text in labels else self.unit_ids[0]

    def swap_units(self):
        a, b = self.from_var.get(), self.to_var.get()
        self.from_var.set(b)
        self.to_var.set(a)
        self.convert_now()

    def value_of(self):
        text = self.val_var.get().strip()
        if not text:
            raise ce.CalcError("Type an amount.")
        return ce.Calculator().evaluate(text)            # (so 5*2 or 1/4 work too)

    def convert_one(self, value, src, dst):
        cat = self.cat_var.get()
        return self.rates.convert(value, src, dst) if cat == "Currency" else ce.convert(value, cat, src, dst)

    def convert_now(self):
        cat = self.cat_var.get()
        try:
            value = self.value_of()
            src, dst = self._selected(self.from_var), self._selected(self.to_var)
            out = self.convert_one(value, src, dst)
        except ce.CalcError as e:
            self.unit_result.config(text="")
            self.unit_note.config(text=str(e))
            self.all_list.delete(0, tk.END)
            return None
        sym = (lambda u: u) if cat == "Currency" else (lambda u: ce.UNITS[cat][u][1])
        self.unit_result.config(text="%s %s" % (ce.format_number(round(out, 6) if abs(out) < 1e15 else out, 10), sym(dst)))
        self.unit_note.config(text="%s %s = %s %s" % (ce.format_number(value), sym(src), ce.format_number(round(out, 8) if abs(out) < 1e15 else out, 12), sym(dst)))
        self.prefs.setdefault("pairs", {})[cat] = [src, dst]
        self.all_list.delete(0, tk.END)
        for u in self.unit_ids:
            try:
                v = self.convert_one(value, src, u)
            except ce.CalcError:
                continue
            name = ce.currency_label(u) if cat == "Currency" else ce.unit_label(cat, u)
            self.all_list.insert(tk.END, "%s:   %s" % (name, ce.format_number(v, 10)))
        return out

    # ---- the exchange rates
    def rates_check(self, force=False):
        """Fetch new rates in the background when they are old (or on the button)."""
        if self.rates_busy or not self.alive:
            return
        if not force and not self.rates.stale():
            return
        self.rates_busy = True
        self.rate_label.config(text="Fetching the exchange rates...")

        def work():
            ok = self.rates.refresh(force=True)
            self.post("rates", ok)
        threading.Thread(target=work, daemon=True).start()

    def handle_message(self, msg):
        if msg and msg[0] == "rates":
            self.rates_busy = False
            if self.cat_var.get() == "Currency":
                keep = (self._selected(self.from_var), self._selected(self.to_var))
                self.prefs.setdefault("pairs", {})["Currency"] = list(keep)
                self.fill_units()
            else:
                self.rate_label.config(text="")

    # ================================================================================== tab 3: distance on a picture
    MODES = (("scale", "Draw the scale line"), ("distance", "Measure a distance"), ("area", "Measure an area"), ("angle", "Measure an angle"))   # (id, text)

    def _build_distance(self, tab):
        self.image = None                  # PIL image
        self.image_name = ""
        self.dpi = 96.0
        self.zoom = 1.0
        self.off = [0.0, 0.0]              # where the picture's top-left is on the canvas
        self.scale = ce.Scale()
        self.calib = []                    # the two points of the scale line (picture pixels)
        self.points = []                   # the points of the measurement being drawn
        self.done = []                     # finished: [{"kind", "pts"}]
        self.photo = None
        self._pan = None
        self.mode_var = tk.StringVar(value="scale")
        self.unit_var = tk.StringVar(value=self.prefs.get("dist_unit", "auto metric"))
        left = tk.Frame(tab, width=300)
        left.pack(side="left", fill="y", padx=(12, 6), pady=12)
        left.pack_propagate(False)
        bar = tk.Frame(left)
        bar.pack(fill="x")
        tk.Button(bar, text="Open picture...", command=self.open_picture).pack(side="left")
        tk.Button(bar, text="Paste", command=self.paste_picture).pack(side="left", padx=6)
        self.file_label = tk.Label(left, text="No picture yet. Open one, or paste a screenshot.", fg="#888888", wraplength=280, justify="left", anchor="w")
        self.file_label.pack(fill="x", pady=(4, 8))
        tk.Label(left, text="1. Set the scale", font=(UI, 10, "bold"), anchor="w").pack(fill="x")
        self.scale_how = tk.StringVar(value="line")
        for text, val in (("A line of a known length", "line"), ("Pixels = length", "pixels"), ("Map scale (1 : N)", "map")):
            tk.Radiobutton(left, text=text, value=val, variable=self.scale_how, command=self.scale_how_changed, anchor="w").pack(fill="x")
        self.scale_box = tk.Frame(left)
        self.scale_box.pack(fill="x", pady=4)
        self.len_var, self.len_unit = tk.StringVar(value="1"), tk.StringVar(value="m")
        self.px_var, self.ratio_var, self.dpi_var = tk.StringVar(value="100"), tk.StringVar(value="25000"), tk.StringVar(value="96")
        self.scale_info = tk.Label(left, text="No scale set.", fg="#c28a00", wraplength=280, justify="left", anchor="w")
        self.scale_info.pack(fill="x")
        tk.Label(left, text="2. Measure", font=(UI, 10, "bold"), anchor="w").pack(fill="x", pady=(8, 0))
        for val, text in self.MODES[1:]:
            tk.Radiobutton(left, text=text, value=val, variable=self.mode_var, command=self.mode_changed, anchor="w").pack(fill="x")
        row = tk.Frame(left)
        row.pack(fill="x", pady=(6, 0))
        tk.Label(row, text="Show in").pack(side="left")
        ttk.Combobox(row, textvariable=self.unit_var, values=["auto metric", "auto imperial"] + list(ce.LENGTH_UNITS), state="readonly", width=14).pack(side="left", padx=6)
        self.unit_var.trace_add("write", lambda *a: self.units_changed())
        btns = tk.Frame(left)
        btns.pack(fill="x", pady=6)
        tk.Button(btns, text="Finish (Enter)", command=self.finish).pack(side="left")
        tk.Button(btns, text="Undo point", command=self.undo).pack(side="left", padx=4)
        tk.Button(btns, text="Clear all", command=self.clear_measures).pack(side="left")
        self.measure_list = tk.Listbox(left, height=7, activestyle="none", font=(UI, 10), exportselection=False)
        self.measure_list.pack(fill="both", expand=True, pady=(4, 0))
        tk.Button(left, text="Save picture with measurements...", command=self.save_annotated).pack(fill="x", pady=(6, 0))
        right = tk.Frame(tab)
        right.pack(side="left", fill="both", expand=True, padx=(6, 12), pady=12)
        self.canvas = core.PreviewCanvas(right, height=460, highlightthickness=1, cursor="crosshair")
        self.canvas.pack(fill="both", expand=True)
        self.status = tk.Label(right, text="Scroll to zoom, drag with the right mouse button (or the middle one) to move the picture.", fg="#888888", anchor="w")
        self.status.pack(fill="x")
        c = self.canvas
        c.bind("<Button-1>", self.canvas_click)
        c.bind("<Double-Button-1>", lambda e: self.finish())
        c.bind("<ButtonPress-2>", self.pan_start)
        c.bind("<ButtonPress-3>", self.pan_start)
        c.bind("<B2-Motion>", self.pan_move)
        c.bind("<B3-Motion>", self.pan_move)
        c.bind("<MouseWheel>", self.wheel)
        c.bind("<Button-4>", self.wheel)
        c.bind("<Button-5>", self.wheel)
        c.bind("<Configure>", lambda e: self.redraw())
        c.bind("<Return>", lambda e: self.finish())
        c.bind("<BackSpace>", lambda e: self.undo())
        c.bind("<Enter>", lambda e: c.focus_set())
        self.scale_how_changed()
        self.mode_changed()

    # ---- the scale
    def scale_how_changed(self):
        for w in self.scale_box.winfo_children():
            w.destroy()
        how = self.scale_how.get()
        box = self.scale_box
        if how == "line":
            tk.Label(box, text="Draw a line on something you know the length of (a ruler, a door, a road), then say how long it is:", wraplength=280, justify="left", anchor="w").grid(row=0, column=0, columnspan=3, sticky="w")
            tk.Button(box, text="Draw the line", command=self.start_scale_line).grid(row=1, column=0, sticky="w", pady=4)
            tk.Entry(box, textvariable=self.len_var, width=8).grid(row=1, column=1, padx=4)
            ttk.Combobox(box, textvariable=self.len_unit, values=list(ce.LENGTH_UNITS), state="readonly", width=4).grid(row=1, column=2)
            tk.Button(box, text="Use the line", command=self.apply_scale).grid(row=2, column=0, sticky="w")
        elif how == "pixels":
            tk.Entry(box, textvariable=self.px_var, width=8).grid(row=0, column=0)
            tk.Label(box, text="pixels =").grid(row=0, column=1, padx=4)
            tk.Entry(box, textvariable=self.len_var, width=8).grid(row=0, column=2)
            ttk.Combobox(box, textvariable=self.len_unit, values=list(ce.LENGTH_UNITS), state="readonly", width=4).grid(row=0, column=3, padx=4)
            tk.Button(box, text="Use this scale", command=self.apply_scale).grid(row=1, column=0, columnspan=3, sticky="w", pady=4)
        else:
            tk.Label(box, text="Scale 1 :").grid(row=0, column=0)
            tk.Entry(box, textvariable=self.ratio_var, width=9).grid(row=0, column=1, padx=4)
            tk.Label(box, text="Picture dpi").grid(row=1, column=0, sticky="e")
            tk.Entry(box, textvariable=self.dpi_var, width=9).grid(row=1, column=1, padx=4)
            tk.Button(box, text="Use this scale", command=self.apply_scale).grid(row=2, column=0, columnspan=2, sticky="w", pady=4)

    def start_scale_line(self):
        self.mode_var.set("scale")
        self.points, self.calib = [], []
        self.mode_changed()
        self.redraw()

    @staticmethod
    def _number(text, what):
        try:
            v = ce.Calculator().evaluate(text)
        except ce.CalcError:
            raise ce.CalcError("%s must be a number." % what) from None
        return v

    def apply_scale(self):
        """Take the scale from the fields (shows a message in the scale box when something is missing)."""
        how = self.scale_how.get()
        try:
            if how == "line":
                if len(self.calib) != 2:
                    raise ce.CalcError("Draw the scale line on the picture first (two clicks).")
                self.scale = ce.Scale.calibrate(self.calib[0], self.calib[1], self._number(self.len_var.get(), "The length"), self.len_unit.get())
            elif how == "pixels":
                self.scale = ce.Scale.from_pixels(self._number(self.px_var.get(), "The pixels"), self._number(self.len_var.get(), "The length"), self.len_unit.get())
            else:
                self.scale = ce.Scale.from_map(self._number(self.ratio_var.get(), "The scale"), self._number(self.dpi_var.get(), "The dpi"))
        except ce.CalcError as e:
            self.scale_info.config(text=str(e), fg="#c0392b")
            return False
        self.mode_var.set("distance")
        self.mode_changed()
        self.scale_info.config(text="Scale set: %s. One pixel is %s." % (self.scale.label, self.format_len(self.scale.per_pixel)), fg="#2f9d4a")
        self.refresh_list()
        self.redraw()
        return True

    # ---- the picture
    def open_picture(self, path=None):
        path = path or type(self).ask_open(self)
        if not path:
            return False
        try:
            with Image.open(path) as im:
                dpi = im.info.get("dpi")
                im = im.convert("RGB")
                im.load()
        except Exception:                                          # noqa: BLE001 - not a picture
            messagebox.showinfo("Calculator", "That file could not be opened as a picture.", parent=self)
            return False
        self.set_image(im, os.path.basename(path), dpi[0] if isinstance(dpi, tuple) and dpi and dpi[0] else None)
        return True

    def paste_picture(self):
        try:
            from PIL import ImageGrab
            got = ImageGrab.grabclipboard()
        except Exception:                                          # noqa: BLE001
            got = None
        if isinstance(got, Image.Image):
            self.set_image(got.convert("RGB"), "pasted picture")
            return True
        if isinstance(got, list) and got and os.path.isfile(got[0]):
            return self.open_picture(got[0])
        messagebox.showinfo("Calculator", "There is no picture on the clipboard.", parent=self)
        return False

    def set_image(self, im, name, dpi=None):
        self.image, self.image_name = im, name
        self.points, self.calib, self.done = [], [], []
        self.scale = ce.Scale()
        if dpi:
            self.dpi_var.set(ce.format_number(round(float(dpi), 2)))
        self.file_label.config(text="%s (%d x %d pixels)" % (name, im.width, im.height), fg="#888888")
        self.scale_info.config(text="No scale set.", fg="#c28a00")
        self.fit()
        self.refresh_list()

    def fit(self):
        if self.image is None:
            return
        self.canvas.update_idletasks()
        cw, ch = max(50, self.canvas.winfo_width()), max(50, self.canvas.winfo_height())
        self.zoom = max(MIN_ZOOM, min(MAX_ZOOM, min(cw / self.image.width, ch / self.image.height, 1.0 if max(self.image.size) < 300 else 99)))
        self.off = [(cw - self.image.width * self.zoom) / 2, (ch - self.image.height * self.zoom) / 2]
        self.redraw()

    # ---- coordinates
    def to_canvas(self, p):
        return p[0] * self.zoom + self.off[0], p[1] * self.zoom + self.off[1]

    def to_image(self, x, y):
        return (x - self.off[0]) / self.zoom, (y - self.off[1]) / self.zoom

    def inside(self, p):
        return self.image is not None and 0 <= p[0] <= self.image.width and 0 <= p[1] <= self.image.height

    # ---- mouse
    def wheel(self, event):
        if self.image is None:
            return
        up = getattr(event, "delta", 0) > 0 or getattr(event, "num", 0) == 4
        factor = 1.25 if up else 1 / 1.25
        new = max(MIN_ZOOM, min(MAX_ZOOM, self.zoom * factor))
        if new == self.zoom:
            return "break"
        ix, iy = self.to_image(event.x, event.y)
        self.zoom = new
        self.off = [event.x - ix * new, event.y - iy * new]
        self.redraw()
        return "break"

    def pan_start(self, event):
        self._pan = (event.x, event.y, self.off[0], self.off[1])

    def pan_move(self, event):
        if self._pan is None or self.image is None:
            return
        self.off = [self._pan[2] + event.x - self._pan[0], self._pan[3] + event.y - self._pan[1]]
        self.redraw()

    def mode_changed(self):
        mode = self.mode_var.get()
        if mode != "scale" and self.points and getattr(self, "_points_mode", mode) != mode:
            self.points = []
        self._points_mode = mode
        hint = {"scale": "Click the two ends of something you know the length of.", "distance": "Click the points of the line you want to measure. Double-click or press Enter when you are done.",
                "area": "Click around the shape. Double-click or press Enter to close it.", "angle": "Click three points: the angle is measured at the middle one."}[mode]
        self.status.config(text=hint)
        self.redraw()

    def canvas_click(self, event):
        if self.image is None:
            self.open_picture()
            return
        p = self.to_image(event.x, event.y)
        if not self.inside(p):
            return
        self.canvas.focus_set()
        mode = self.mode_var.get()
        if mode == "scale":
            if len(self.calib) >= 2:
                self.calib = []
            self.calib.append(p)
            if len(self.calib) == 2:
                self.status.config(text="Now type how long that line really is and press \"Use the line\".")
        else:
            self.points.append(p)
            if mode == "angle" and len(self.points) == 3:
                self.finish()
                return
        self.redraw()

    # ---- measuring
    def format_len(self, metres):
        unit = self.unit_var.get()
        if unit.startswith("auto"):
            u, v = ce.best_unit(metres, "imperial" if "imperial" in unit else "metric")
        else:
            u, v = unit, metres / ce.LENGTH_UNITS[unit]
        return "%s %s" % (ce.format_number(round(v, 4) if abs(v) < 1e6 else v, 6), u)

    def format_area(self, square_metres):
        unit = self.unit_var.get()
        if unit.startswith("auto"):
            if "imperial" in unit:
                ft2 = square_metres / 0.09290304
                return "%s ac" % ce.format_number(round(square_metres / 4046.8564224, 4), 6) if ft2 >= 43560 else "%s ft²" % ce.format_number(round(ft2, 3), 6)
            if square_metres >= 1e6:
                return "%s km²" % ce.format_number(round(square_metres / 1e6, 4), 6)
            if square_metres >= 1e4:
                return "%s ha" % ce.format_number(round(square_metres / 1e4, 4), 6)
            return "%s m²" % ce.format_number(round(square_metres, 4), 6)
        return "%s %s²" % (ce.format_number(round(square_metres / ce.LENGTH_UNITS[unit] ** 2, 4), 6), unit)

    def measure_text(self, kind, pts):
        if kind == "angle":
            return "Angle: %s°" % ce.format_number(round(ce.angle_at(*pts), 2))
        if not self.scale.ready:
            return "Set the scale first"
        if kind == "distance":
            return "Distance: " + self.format_len(self.scale.per_pixel * ce.path_length(pts))
        return "Area: %s (around: %s)" % (self.format_area(self.scale.area(ce.polygon_area(pts), "m")), self.format_len(self.scale.per_pixel * ce.polygon_perimeter(pts)))

    def finish(self):
        mode = self.mode_var.get()
        pts = list(self.points)
        if mode == "scale" or not pts:
            return False
        need = {"distance": 2, "area": 3, "angle": 3}[mode]
        if len(pts) < need:
            self.status.config(text="Click at least %d points first." % need)
            return False
        if mode != "angle" and not self.scale.ready:
            self.status.config(text="Set the scale first (step 1).")
            return False
        self.done.append({"kind": mode, "pts": pts})
        self.points = []
        self.refresh_list()
        self.redraw()
        return True

    def undo(self):
        if self.mode_var.get() == "scale":
            if self.calib:
                self.calib.pop()
        elif self.points:
            self.points.pop()
        elif self.done:
            self.done.pop()
        self.refresh_list()
        self.redraw()

    def clear_measures(self):
        self.points, self.done = [], []
        if self.mode_var.get() == "scale":
            self.calib = []
        self.refresh_list()
        self.redraw()

    def units_changed(self):
        self.prefs["dist_unit"] = self.unit_var.get()
        if self.scale.ready:
            self.scale_info.config(text="Scale set: %s. One pixel is %s." % (self.scale.label, self.format_len(self.scale.per_pixel)), fg="#2f9d4a")
        self.refresh_list()
        self.redraw()

    def refresh_list(self):
        self.measure_list.delete(0, tk.END)
        for i, m in enumerate(self.done, 1):
            self.measure_list.insert(tk.END, "%d. %s" % (i, self.measure_text(m["kind"], m["pts"])))

    def live_text(self):
        """The measurement of the points being drawn right now."""
        mode, pts = self.mode_var.get(), self.points
        if mode == "scale" and len(self.calib) == 2:
            return "%s pixels" % ce.format_number(round(ce.pixel_distance(*self.calib), 1))
        if mode == "distance" and len(pts) >= 2 and self.scale.ready:
            return self.format_len(self.scale.per_pixel * ce.path_length(pts))
        if mode == "area" and len(pts) >= 3 and self.scale.ready:
            return self.format_area(self.scale.area(ce.polygon_area(pts), "m"))
        if mode == "angle" and len(pts) >= 3:
            return "%s°" % ce.format_number(round(ce.angle_at(*pts[:3]), 1))
        return ""

    # ---- drawing
    def redraw(self):
        c = self.canvas
        c.delete("all")
        if self.image is None:
            c.create_text(max(50, c.winfo_width()) / 2, max(50, c.winfo_height()) / 2, text="Open a picture, or paste a screenshot, then click on it.", fill="#888888", font=(UI, 12))
            return
        cw, ch = max(1, c.winfo_width()), max(1, c.winfo_height())
        z, ox, oy = self.zoom, self.off[0], self.off[1]
        x0, y0 = max(0, int(math.floor(-ox / z))), max(0, int(math.floor(-oy / z)))
        x1, y1 = min(self.image.width, int(math.ceil((cw - ox) / z))), min(self.image.height, int(math.ceil((ch - oy) / z)))
        if x1 > x0 and y1 > y0:
            crop = self.image.crop((x0, y0, x1, y1))
            size = (max(1, int(round((x1 - x0) * z))), max(1, int(round((y1 - y0) * z))))
            if size[0] * size[1] < 36_000_000:
                crop = crop.resize(size, Image.NEAREST if z >= 3 else Image.BILINEAR if z >= 1 else Image.LANCZOS)
                self.photo = ImageTk.PhotoImage(crop)
                c.create_image(x0 * z + ox, y0 * z + oy, image=self.photo, anchor="nw")
        for m in self.done:
            self.draw_shape(m["kind"], m["pts"], "#ffcc00", self.measure_text(m["kind"], m["pts"]).split(": ", 1)[-1] if self.scale.ready or m["kind"] == "angle" else "")
        if len(self.calib) >= 1:
            self.draw_shape("distance", self.calib, "#ff4a4a", self.live_text() if self.mode_var.get() == "scale" else "", dots=True)
        if self.points:
            self.draw_shape(self.mode_var.get(), self.points, "#4ac8ff", self.live_text(), dots=True, closed=False)

    def draw_shape(self, kind, pts, colour, label, dots=True, closed=True):
        c = self.canvas
        cp = [self.to_canvas(p) for p in pts]
        flat = [v for p in cp for v in p]
        if kind == "area" and len(cp) >= 3:
            if closed:
                c.create_polygon(flat, fill=colour, stipple="gray25", outline=colour, width=2)
            else:
                c.create_line(flat + list(cp[0]), fill=colour, width=2, dash=(4, 3))
        elif kind == "angle" and len(cp) >= 2:
            c.create_line(flat, fill=colour, width=2)
        elif len(cp) >= 2:
            c.create_line(flat, fill=colour, width=2)
        for x, y in cp:
            c.create_oval(x - 4, y - 4, x + 4, y + 4, fill=colour, outline="#000000")
        if label and cp:
            mx = sum(p[0] for p in cp) / len(cp)
            my = sum(p[1] for p in cp) / len(cp) - 12
            c.create_text(mx + 1, my + 1, text=label, fill="#000000", font=(UI, 10, "bold"))
            c.create_text(mx, my, text=label, fill="#ffffff", font=(UI, 10, "bold"))

    def save_annotated(self, path=None):
        if self.image is None:
            messagebox.showinfo("Calculator", "Open a picture first.", parent=self)
            return False
        path = path or filedialog.asksaveasfilename(parent=self, title="Save the picture", defaultextension=".png", filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg")])
        if not path:
            return False
        im = self.image.copy()
        d = ImageDraw.Draw(im)
        w = max(2, int(max(im.size) / 400))
        for m in self.done:
            pts, kind = m["pts"], m["kind"]
            line = pts + ([pts[0]] if kind == "area" and len(pts) > 2 else [])
            d.line(line, fill="#ffcc00", width=w)
            for x, y in pts:
                d.ellipse([x - w * 1.5, y - w * 1.5, x + w * 1.5, y + w * 1.5], fill="#ffcc00", outline="#000000")
            text = self.measure_text(kind, pts).split(": ", 1)[-1]
            cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
            d.text((cx + 1, cy + 1), text, fill="#000000")
            d.text((cx, cy), text, fill="#ffffff")
        try:
            im.save(path)
        except OSError:
            messagebox.showerror("Calculator", "The picture could not be saved there.", parent=self)
            return False
        return True
