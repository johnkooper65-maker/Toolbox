"""The Calculator tool's brains (no Tk in here, so it can be tested without a window).

* `Calculator`: a safe expression evaluator (no eval): + - * / ^ ** % (percent) mod !, brackets, implicit multiplication (2pi, 3(4+5)),
  constants (pi, e, tau, phi), functions (sin, cos, tan, asin..., sqrt, cbrt, ln, log, log2, exp, abs, floor, ceil, round, fact, gcd, lcm,
  min, max, pow, root, hypot, sum, avg, ...), `ans` for the last answer, degrees or radians.
* Units: length, mass, area, volume, speed, temperature, time, data, energy, pressure and angle.
* `Rates`: money. The rates come from a public feed that needs no key (the fawazahmed0 currency API on jsDelivr, which is released into the
  public domain (CC0), its mirror, or the European Central Bank's reference rates), are kept on disk, and a small built-in table is used
  when there is no internet at all (and says so).
* Measuring: the scale of a picture and the length / area of what was drawn on it."""
import json
import math
import os
import re
import time
import xml.etree.ElementTree as ET


def http_get(url, timeout=12, max_bytes=2 * 1024 * 1024):
    """The bytes at an https address (the exchange rate feeds). Raises when it cannot be fetched."""
    import urllib.request
    if not re.match(r"https://", url):
        raise CalcError("Not a web address.")
    req = urllib.request.Request(url, headers={"User-Agent": "Toolbox-Calculator/1.0", "Accept": "application/json, application/xml, */*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise CalcError("That answer is too big.")
    return data


class CalcError(Exception):
    """Something the person typed that cannot be calculated (the message is meant to be shown as it is)."""


# ================================================================================================ the calculator
MAX_BITS = 200000           # the biggest whole number an answer may have (bits), so 9^9^9 cannot hang the window
MAX_FACT = 3000


def _need_int(x, what="This"):
    if isinstance(x, float):
        if not math.isfinite(x) or x != int(x):
            raise CalcError("%s needs a whole number." % what)
        return int(x)
    return x


def _fact(x):
    n = _need_int(x, "A factorial")
    if n < 0:
        raise CalcError("A factorial needs a number that is zero or more.")
    if n > MAX_FACT:
        raise CalcError("That factorial is too big (the limit is %d!)." % MAX_FACT)
    return math.factorial(n)


def _pow(a, b):
    if isinstance(a, int) and isinstance(b, int) and b >= 0:
        if a not in (0, 1, -1) and abs(b) * max(1, a.bit_length()) > MAX_BITS:
            raise CalcError("That number would be too big to show.")
        return a ** b
    try:
        r = a ** b
    except ZeroDivisionError:
        raise CalcError("Zero cannot be raised to a negative power.") from None
    except OverflowError:
        raise CalcError("That number is too big.") from None
    if isinstance(r, complex):
        raise CalcError("That has no real answer (a negative number to a fractional power).")
    return r


def _div(a, b):
    if b == 0:
        raise CalcError("Cannot divide by zero.")
    if isinstance(a, int) and isinstance(b, int) and a % b == 0:
        return a // b
    return a / b


def _mod(a, b):
    if b == 0:
        raise CalcError("Cannot divide by zero.")
    return a % b


def _root(x, n=2):
    n = _need_int(n, "A root")
    if n == 0:
        raise CalcError("A zeroth root does not exist.")
    if x < 0:
        if n % 2 == 0:
            raise CalcError("An even root of a negative number is not a real number.")
        return -((-x) ** (1.0 / n))
    r = x ** (1.0 / n)
    rr = round(r)
    return rr if isinstance(x, int) and rr ** n == x else r


def _sqrt(x):
    if x < 0:
        raise CalcError("The square root of a negative number is not a real number.")
    if isinstance(x, int):
        r = math.isqrt(x)
        if r * r == x:
            return r
    return math.sqrt(x)


def _ln(x):
    if x <= 0:
        raise CalcError("A logarithm needs a number above zero.")
    return math.log(x)


def _log(x, base=10):
    if x <= 0 or base <= 0 or base == 1:
        raise CalcError("A logarithm needs a number above zero (and a base above zero, not 1).")
    return math.log(x, base)


def _round(x, digits=0):
    digits = _need_int(digits, "Rounding")
    r = round(x + (1e-12 * (1 if x >= 0 else -1) if isinstance(x, float) else 0), digits)
    return int(r) if digits <= 0 else r


def _gcd(*a):
    out = 0
    for v in a:
        out = math.gcd(out, abs(_need_int(v, "gcd")))
    return out


def _lcm(*a):
    out = 1
    for v in a:
        v = abs(_need_int(v, "lcm"))
        out = out * v // math.gcd(out, v) if v else 0
    return out


def _safe1(fn, what):
    def run(x):
        try:
            return fn(x)
        except (ValueError, OverflowError):
            raise CalcError("%s is not possible for that number." % what) from None
    return run


class Calculator:
    """Evaluates what is typed. `degrees` decides what the angle functions use."""
    CONSTANTS = {"pi": math.pi, "e": math.e, "tau": math.tau, "phi": (1 + 5 ** 0.5) / 2}
    ALIASES = {"π": "pi", "τ": "tau", "φ": "phi"}
    VARIADIC = {"min": min, "max": max, "gcd": _gcd, "lcm": _lcm, "hypot": math.hypot}

    def __init__(self, degrees=True):
        self.degrees = degrees
        self.ans = 0
        self.vars = {}
        self.history = []                         # [(expression, answer text)]
        self.funcs = self._table()

    # ---- the functions
    def _a(self, x):                              # the angle as typed -> radians
        return math.radians(x) if self.degrees else x

    def _back(self, x):                           # radians -> the angle as shown
        return math.degrees(x) if self.degrees else x

    def _table(self):
        t = {
            "sin": _safe1(lambda x: math.sin(self._a(x)), "sin"), "cos": _safe1(lambda x: math.cos(self._a(x)), "cos"),
            "tan": _safe1(lambda x: math.tan(self._a(x)), "tan"),
            "asin": _safe1(lambda x: self._back(math.asin(x)), "asin"), "acos": _safe1(lambda x: self._back(math.acos(x)), "acos"),
            "atan": _safe1(lambda x: self._back(math.atan(x)), "atan"),
            "sinh": _safe1(math.sinh, "sinh"), "cosh": _safe1(math.cosh, "cosh"), "tanh": _safe1(math.tanh, "tanh"),
            "sqrt": _sqrt, "cbrt": lambda x: _root(x, 3), "root": _root, "ln": _ln, "log": _log, "log2": lambda x: _log(x, 2),
            "log10": lambda x: _log(x, 10), "exp": _safe1(math.exp, "exp"), "abs": abs, "floor": lambda x: int(math.floor(x)),
            "ceil": lambda x: int(math.ceil(x)), "trunc": lambda x: int(math.trunc(x)), "round": _round, "fact": _fact,
            "pow": _pow, "sign": lambda x: (x > 0) - (x < 0), "deg": math.degrees, "rad": math.radians,
            "mod": _mod, "frac": lambda x: x - math.trunc(x), "atan2": lambda y, x: self._back(math.atan2(y, x)),
            "nPr": lambda n, r: math.perm(_need_int(n), _need_int(r)), "nCr": lambda n, r: math.comb(_need_int(n), _need_int(r)),
        }
        t["sqr"] = lambda x: x * x
        t["square"] = t["sqr"]
        t["lg"] = t["log10"]
        t["fac"] = t["fact"]
        t["ncr"], t["npr"] = t["nCr"], t["nPr"]
        t["arcsin"], t["arccos"], t["arctan"] = t["asin"], t["acos"], t["atan"]
        return t

    # ---- tokens
    TOKEN = re.compile(r"\s*(?:(?P<num>\d+(?:[.]\d+)?(?:[eE][+-]?\d+)?|[.]\d+)|(?P<name>[A-Za-z_πτφ][A-Za-z_0-9]*)|(?P<op>\*\*|//|[-+*/^%!(),;=√]))")

    @staticmethod
    def clean(text):
        s = str(text).strip()
        for a, b in (("×", "*"), ("·", "*"), ("÷", "/"), ("−", "-"), ("–", "-"), ("—", "-"), ("²", "^2"),
                     ("³", "^3"), ("[", "("), ("]", ")"), ("{", "("), ("}", ")"), (" ", " ")):
            s = s.replace(a, b)
        return s

    def tokens(self, text):
        s = self.clean(text)
        out, pos = [], 0
        while pos < len(s):
            if s[pos].isspace():
                pos += 1
                continue
            m = self.TOKEN.match(s, pos)
            if not m:
                raise CalcError("I don't understand \"%s\"." % s[pos:pos + 8].strip())
            pos = m.end()
            if m.group("num") is not None:
                raw = m.group("num")
                depth = sum(1 for k, v in out if (k, v) == ("op", "(")) - sum(1 for k, v in out if (k, v) == ("op", ")"))
                dec = re.compile(r",(\d+)").match(s, pos) if (depth <= 0 and raw.isdigit()) else None
                if dec:                                          # 3,5 = 3.5 (a decimal comma) outside of brackets; inside them a comma separates
                    raw = raw + "." + dec.group(1)
                    pos = dec.end()
                out.append(("num", float(raw) if any(c in raw for c in ".eE") else int(raw)))
            elif m.group("name") is not None:
                name = m.group("name")
                out.append(("name", self.ALIASES.get(name, name)))
            else:
                op = m.group("op")
                out.append(("op", "**" if op == "^" else ("sqrt" if op == "√" else op)))
        return out

    # ---- the parser (recursive descent over the tokens)
    def evaluate(self, text):
        """The value of `text` (an int or a float). Raises CalcError."""
        toks = self.tokens(text)
        if not toks:
            raise CalcError("Type something to calculate.")
        if len(toks) > 400:
            raise CalcError("That is too long.")
        self._t, self._i, self._depth = toks, 0, 0
        # name = expression  -> keeps a variable
        if len(toks) >= 3 and toks[0][0] == "name" and toks[1] == ("op", "=") and toks[0][1] not in self.CONSTANTS and toks[0][1] not in self.funcs \
                and toks[0][1] != "ans":
            name = toks[0][1]
            self._i = 2
            value = self._expr()
            self._end()
            self.vars[name] = value
            return value
        value = self._expr()
        self._end()
        return value

    def _end(self):
        if self._i < len(self._t):
            kind, val = self._t[self._i]
            raise CalcError("Unexpected \"%s\"." % (val if kind != "num" else format_number(val)))

    def _peek(self):
        return self._t[self._i] if self._i < len(self._t) else (None, None)

    def _eat(self, op):
        if self._peek() == ("op", op):
            self._i += 1
            return True
        return False

    def _expr(self):                              # + -
        self._depth += 1
        if self._depth > 60:
            raise CalcError("Too many brackets inside each other.")
        v = self._term()
        while True:
            if self._eat("+"):
                r = self._term()
                v = self._percent_of(v, r, "+")
            elif self._eat("-"):
                r = self._term()
                v = self._percent_of(v, r, "-")
            else:
                break
        self._depth -= 1
        return v

    def _percent_of(self, left, right, op):
        """100 + 10%  ->  110 (a percent after + or - is a share of the left side)."""
        if getattr(self, "_pct", False):
            self._pct = False
            right = left * right
        return left + right if op == "+" else left - right

    def _term(self):                              # * / // mod and implicit multiplication
        v = self._unary()
        while True:
            kind, val = self._peek()
            if self._eat("*"):
                v = self._guard(v * self._unary())
            elif self._eat("/"):
                v = _div(v, self._unary())
            elif self._eat("//"):
                d = self._unary()
                if d == 0:
                    raise CalcError("Cannot divide by zero.")
                v = v // d
            elif kind == "name" and val == "mod":
                self._i += 1
                v = _mod(v, self._unary())
            elif kind == "num" or (kind == "name" and val != "mod") or (kind == "op" and val in ("(", "sqrt")):
                if kind == "num" and self._i > 0 and self._t[self._i - 1][0] == "num":
                    raise CalcError("Put an operator between the numbers.")
                v = self._guard(v * self._unary())
            else:
                break
        return v

    @staticmethod
    def _guard(v):
        if isinstance(v, int) and v.bit_length() > MAX_BITS:
            raise CalcError("That number would be too big to show.")
        if isinstance(v, float) and not math.isfinite(v):
            raise CalcError("That number is too big.")
        return v

    def _unary(self):
        if self._eat("-"):
            return -self._unary()
        if self._eat("+"):
            return self._unary()
        return self._power()

    def _power(self):
        base = self._postfix()
        if self._eat("**"):
            exp = self._unary_pow()
            return self._guard(_pow(base, exp))
        return base

    def _unary_pow(self):                         # right-associative: 2^3^2 = 2^9, and 2^-1 works
        if self._eat("-"):
            return -self._unary_pow()
        if self._eat("+"):
            return self._unary_pow()
        return self._power()

    def _postfix(self):
        v = self._atom()
        while True:
            if self._eat("!"):
                v = _fact(v)
            elif self._peek() == ("op", "%"):
                # "mod" is the remainder; % after a value is a percent when nothing that can start a value follows
                nxt = self._t[self._i + 1] if self._i + 1 < len(self._t) else (None, None)
                if nxt[0] in ("num", "name") or nxt == ("op", "(") or nxt == ("op", "sqrt"):
                    if nxt[0] == "name" and nxt[1] == "mod":
                        self._i += 1
                        self._pct = self._pct_after_plus()
                        v = v / 100
                        continue
                    self._i += 1                  # a % b = the remainder
                    v = _mod(v, self._unary())
                    continue
                self._i += 1
                self._pct = self._pct_after_plus()
                v = v / 100
            else:
                break
        return v

    def _pct_after_plus(self):
        """True when the percent sits right after a + or - (so 200 + 10% means 200 + 10% of 200)."""
        j = self._i - 2                                        # the number in front of the %
        return j >= 1 and self._t[j - 1] in (("op", "+"), ("op", "-")) and self._t[j][0] == "num"

    def _args(self):
        """The arguments of a function call, after the opening bracket (separated by ; or , )."""
        args = []
        if self._eat(")"):
            return args
        while True:
            args.append(self._expr())
            if self._eat(",") or self._eat(";"):
                continue
            if self._eat(")"):
                return args
            raise CalcError("A bracket is not closed.")

    def _atom(self):
        kind, val = self._peek()
        if kind == "num":
            self._i += 1
            return val
        if kind == "op" and val == "(":
            self._i += 1
            v = self._expr()
            if not self._eat(")"):
                raise CalcError("A bracket is not closed.")
            return v
        if kind == "op" and val == "sqrt":
            self._i += 1
            return _sqrt(self._unary())
        if kind == "name":
            self._i += 1
            if val == "ans":
                return self.ans
            if val in self.vars:
                return self.vars[val]
            if val in self.CONSTANTS and self._peek() != ("op", "("):
                return self.CONSTANTS[val]
            low = val if val in self.funcs or val in self.VARIADIC or val in ("sum", "avg", "mean") else val.lower()
            if low in self.funcs or low in self.VARIADIC or low in ("sum", "avg", "mean"):
                if self._peek() == ("op", "("):
                    self._i += 1
                    args = self._args()
                else:                              # sin 30, sqrt 16: one argument without brackets
                    if self._peek()[0] is None or self._peek()[0] == "op" and self._peek()[1] not in ("-", "+", "sqrt"):
                        raise CalcError("\"%s\" needs a number." % val)
                    args = [self._power_arg()]
                return self._call(low, args)
            if val.lower() in self.CONSTANTS:
                return self.CONSTANTS[val.lower()]
            raise CalcError("I don't know \"%s\"." % val)
        if kind is None:
            raise CalcError("The calculation ends too early.")
        raise CalcError("Unexpected \"%s\"." % val)

    def _power_arg(self):
        if self._eat("-"):
            return -self._power_arg()
        if self._eat("+"):
            return self._power_arg()
        return self._power()

    def _call(self, name, args):
        try:
            if name in self.VARIADIC:
                if not args:
                    raise CalcError("\"%s\" needs numbers." % name)
                return self.VARIADIC[name](*args)
            if name == "sum":
                return sum(args)
            if name in ("avg", "mean"):
                if not args:
                    raise CalcError("\"%s\" needs numbers." % name)
                return sum(args) / len(args)
            fn = self.funcs[name]
            return self._guard(fn(*args))
        except TypeError:
            raise CalcError("\"%s\" got the wrong number of values." % name) from None
        except (ValueError, OverflowError):
            raise CalcError("\"%s\" is not possible for that." % name) from None
        except ZeroDivisionError:
            raise CalcError("Cannot divide by zero.") from None

    # ---- the public way in
    def calculate(self, text):
        """Evaluate and remember: returns the answer as text (and ans is set). Raises CalcError."""
        self._pct = False
        value = self.evaluate(text)
        if isinstance(value, float) and not math.isfinite(value):
            raise CalcError("That number is too big.")
        self.ans = value
        shown = format_number(value)
        self.history.append((str(text).strip(), shown))
        del self.history[:-100]
        return shown


def format_number(x, digits=12):
    """A number as the calculator shows it: whole numbers in full (up to a size), others with at most `digits` significant digits, no 0.30000000000000004."""
    if isinstance(x, bool):
        x = int(x)
    if isinstance(x, int):
        s = str(x)
        if len(s.lstrip("-")) > 40:
            return "%.*e" % (digits - 1, x)
        return s
    if x != x:
        return "not a number"
    if x in (math.inf, -math.inf):
        return "too big"
    if x == int(x) and abs(x) < 1e15:
        return str(int(x))
    s = "%.*g" % (digits, x)
    if "e" in s:
        mant, exp = s.split("e")
        mant = mant.rstrip("0").rstrip(".") if "." in mant else mant
        return "%se%s%d" % (mant, "-" if exp.startswith("-") else "+", abs(int(exp)))
    return s.rstrip("0").rstrip(".") if "." in s else s


# ================================================================================================ units
# category -> (unit id -> (name, symbol, how many of the base unit it is)); temperature is special (see convert_temperature)
UNITS = {
    "Length": {"m": ("Metre", "m", 1.0), "km": ("Kilometre", "km", 1000.0), "cm": ("Centimetre", "cm", 0.01), "mm": ("Millimetre", "mm", 0.001),
               "um": ("Micrometre", "µm", 1e-6), "nm": ("Nanometre", "nm", 1e-9),
               "mi": ("Mile", "mi", 1609.344), "yd": ("Yard", "yd", 0.9144), "ft": ("Foot", "ft", 0.3048), "in": ("Inch", "in", 0.0254),
               "nmi": ("Nautical mile", "nmi", 1852.0), "ly": ("Light year", "ly", 9.4607304725808e15), "au": ("Astronomical unit", "au", 1.495978707e11)},
    "Mass": {"kg": ("Kilogram", "kg", 1.0), "g": ("Gram", "g", 0.001), "mg": ("Milligram", "mg", 1e-6), "t": ("Tonne", "t", 1000.0),
             "lb": ("Pound", "lb", 0.45359237), "oz": ("Ounce", "oz", 0.028349523125), "st": ("Stone", "st", 6.35029318),
             "ton": ("US ton", "ton", 907.18474), "ct": ("Carat", "ct", 0.0002)},
    "Area": {"m2": ("Square metre", "m²", 1.0), "km2": ("Square kilometre", "km²", 1e6), "cm2": ("Square centimetre", "cm²", 1e-4),
             "ha": ("Hectare", "ha", 1e4), "ac": ("Acre", "ac", 4046.8564224), "ft2": ("Square foot", "ft²", 0.09290304),
             "in2": ("Square inch", "in²", 0.00064516), "yd2": ("Square yard", "yd²", 0.83612736), "mi2": ("Square mile", "mi²", 2589988.110336)},
    "Volume": {"l": ("Litre", "L", 1.0), "ml": ("Millilitre", "mL", 0.001), "m3": ("Cubic metre", "m³", 1000.0),
               "gal": ("US gallon", "gal", 3.785411784), "qt": ("US quart", "qt", 0.946352946), "pt": ("US pint", "pt", 0.473176473),
               "cup": ("US cup", "cup", 0.2365882365), "floz": ("US fluid ounce", "fl oz", 0.0295735295625), "tbsp": ("Tablespoon (US)", "tbsp", 0.01478676478125),
               "tsp": ("Teaspoon (US)", "tsp", 0.00492892159375), "igal": ("UK gallon", "UK gal", 4.54609), "ft3": ("Cubic foot", "ft³", 28.316846592)},
    "Speed": {"ms": ("Metre per second", "m/s", 1.0), "kmh": ("Kilometre per hour", "km/h", 1 / 3.6), "mph": ("Mile per hour", "mph", 0.44704),
              "kn": ("Knot", "kn", 1852 / 3600), "fts": ("Foot per second", "ft/s", 0.3048), "mach": ("Mach (sea level)", "Mach", 340.29)},
    "Time": {"s": ("Second", "s", 1.0), "ms": ("Millisecond", "ms", 0.001), "min": ("Minute", "min", 60.0), "h": ("Hour", "h", 3600.0),
             "d": ("Day", "d", 86400.0), "wk": ("Week", "wk", 604800.0), "mo": ("Month (30.44 days)", "mo", 2629746.0), "yr": ("Year (365.25 days)", "yr", 31557600.0)},
    "Data": {"b": ("Byte", "B", 1.0), "kb": ("Kilobyte (1000)", "kB", 1e3), "mb": ("Megabyte (1000²)", "MB", 1e6), "gb": ("Gigabyte (1000³)", "GB", 1e9),
             "tb": ("Terabyte (1000⁴)", "TB", 1e12), "kib": ("Kibibyte (1024)", "KiB", 1024.0), "mib": ("Mebibyte (1024²)", "MiB", 1024.0 ** 2),
             "gib": ("Gibibyte (1024³)", "GiB", 1024.0 ** 3), "tib": ("Tebibyte (1024⁴)", "TiB", 1024.0 ** 4), "bit": ("Bit", "bit", 0.125)},
    "Energy": {"j": ("Joule", "J", 1.0), "kj": ("Kilojoule", "kJ", 1000.0), "cal": ("Calorie (small)", "cal", 4.184), "kcal": ("Kilocalorie (food)", "kcal", 4184.0),
               "wh": ("Watt hour", "Wh", 3600.0), "kwh": ("Kilowatt hour", "kWh", 3.6e6), "btu": ("BTU", "BTU", 1055.05585262), "ev": ("Electronvolt", "eV", 1.602176634e-19)},
    "Pressure": {"pa": ("Pascal", "Pa", 1.0), "kpa": ("Kilopascal", "kPa", 1000.0), "bar": ("Bar", "bar", 1e5), "mbar": ("Millibar", "mbar", 100.0),
                 "atm": ("Atmosphere", "atm", 101325.0), "psi": ("Pound per square inch", "psi", 6894.757293168), "mmhg": ("Millimetre of mercury", "mmHg", 133.322387415)},
    "Angle": {"deg": ("Degree", "°", 1.0), "rad": ("Radian", "rad", 180 / math.pi), "grad": ("Gradian", "grad", 0.9), "turn": ("Turn", "turn", 360.0),
              "arcmin": ("Arcminute", "'", 1 / 60), "arcsec": ("Arcsecond", "\"", 1 / 3600)},
    "Temperature": {"c": ("Celsius", "°C", None), "f": ("Fahrenheit", "°F", None), "k": ("Kelvin", "K", None)},
}
CATEGORIES = tuple(UNITS) + ("Currency",)
COMMON_PAIRS = {"Length": ("km", "mi"), "Mass": ("kg", "lb"), "Area": ("m2", "ft2"), "Volume": ("l", "gal"), "Speed": ("kmh", "mph"), "Time": ("h", "min"),
                "Data": ("gb", "mb"), "Energy": ("kcal", "kj"), "Pressure": ("bar", "psi"), "Angle": ("deg", "rad"), "Temperature": ("c", "f")}


def convert_temperature(value, src, dst):
    if src == dst:
        return value
    k = {"c": value + 273.15, "f": (value - 32) * 5 / 9 + 273.15, "k": value}[src]
    if k < -1e-9:
        raise CalcError("That is colder than absolute zero.")
    return {"c": k - 273.15, "f": (k - 273.15) * 9 / 5 + 32, "k": k}[dst]


def convert(value, category, src, dst):
    """`value` of unit `src` in unit `dst` (ids from UNITS). Raises CalcError for an unknown unit. (Money: see Rates.)"""
    table = UNITS.get(category)
    if table is None or src not in table or dst not in table:
        raise CalcError("I don't know that unit.")
    if category == "Temperature":
        return convert_temperature(value, src, dst)
    return value * table[src][2] / table[dst][2]


def unit_label(category, uid):
    """The text of a unit in a menu: 'Kilometre (km)'."""
    name, symbol = UNITS[category][uid][0], UNITS[category][uid][1]
    return "%s (%s)" % (name, symbol) if name != symbol else name


# ================================================================================================ money
CURRENCY_NAMES = {
    "EUR": "Euro", "USD": "US dollar", "GBP": "British pound", "JPY": "Japanese yen", "CHF": "Swiss franc", "CAD": "Canadian dollar",
    "AUD": "Australian dollar", "NZD": "New Zealand dollar", "CNY": "Chinese yuan", "HKD": "Hong Kong dollar", "SGD": "Singapore dollar",
    "SEK": "Swedish krona", "NOK": "Norwegian krone", "DKK": "Danish krone", "PLN": "Polish zloty", "CZK": "Czech koruna", "HUF": "Hungarian forint",
    "RON": "Romanian leu", "BGN": "Bulgarian lev", "TRY": "Turkish lira", "ILS": "Israeli shekel", "INR": "Indian rupee", "KRW": "South Korean won",
    "THB": "Thai baht", "IDR": "Indonesian rupiah", "MYR": "Malaysian ringgit", "PHP": "Philippine peso", "VND": "Vietnamese dong",
    "MXN": "Mexican peso", "BRL": "Brazilian real", "ARS": "Argentine peso", "CLP": "Chilean peso", "COP": "Colombian peso", "PEN": "Peruvian sol",
    "ZAR": "South African rand", "EGP": "Egyptian pound", "NGN": "Nigerian naira", "KES": "Kenyan shilling", "MAD": "Moroccan dirham",
    "AED": "UAE dirham", "SAR": "Saudi riyal", "QAR": "Qatari riyal", "UAH": "Ukrainian hryvnia", "ISK": "Icelandic krona", "RUB": "Russian ruble",
    "PKR": "Pakistani rupee", "BDT": "Bangladeshi taka", "TWD": "New Taiwan dollar",
}
# Rates per 1 EUR, only used when nothing was ever fetched (the day they were written is shown). They are approximate on purpose.
BUILTIN_DATE = "2026-12-14"
BUILTIN_RATES = {
    "EUR": 1.0, "USD": 1.0756, "GBP": 0.8352, "JPY": 174.1, "CHF": 0.935, "CAD": 1.47, "AUD": 1.64, "NZD": 1.78, "CNY": 7.8, "HKD": 8.4, "SGD": 1.45,
    "SEK": 11.3, "NOK": 11.6, "DKK": 7.4754, "PLN": 4.3, "CZK": 24.5, "HUF": 395.0, "RON": 4.97, "BGN": 1.9558, "TRY": 36.0, "ILS": 3.9, "INR": 90.0,
    "KRW": 1450.0, "THB": 37.5, "IDR": 17000.0, "MYR": 4.8, "PHP": 62.0, "VND": 27000.0, "MXN": 20.0, "BRL": 6.0, "ARS": 1000.0, "CLP": 1000.0,
    "COP": 4500.0, "PEN": 4.0, "ZAR": 19.5, "EGP": 52.0, "NGN": 1700.0, "KES": 139.0, "MAD": 10.8, "AED": 3.95, "SAR": 4.03, "QAR": 3.92,
    "UAH": 44.0, "ISK": 148.0, "RUB": 105.0, "PKR": 300.0, "BDT": 128.0, "TWD": 34.5,
}
RATE_SOURCES = (
    ("fawazahmed0 currency-api (jsDelivr)", "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/eur.json", "fawaz"),
    ("fawazahmed0 currency-api (Cloudflare)", "https://latest.currency-api.pages.dev/v1/currencies/eur.json", "fawaz"),
    ("European Central Bank", "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml", "ecb"),
)
RATE_MAX_AGE = 12 * 3600       # seconds after which the rates are fetched again when the tool opens


def parse_rates(kind, data):
    """(date, {CODE: per 1 EUR}) from what a source sent (bytes or text). Raises CalcError when it makes no sense."""
    if isinstance(data, bytes):
        data = data.decode("utf-8", "replace")
    try:
        if kind == "fawaz":
            raw = json.loads(data)
            table = raw["eur"]
            rates = {k.upper(): float(v) for k, v in table.items() if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 and k.upper() in CURRENCY_NAMES}
            date = str(raw.get("date", ""))
        elif kind == "ecb":
            root = ET.fromstring(data)
            rates, date = {"EUR": 1.0}, ""
            for el in root.iter():
                if el.tag.endswith("Cube") and "time" in el.attrib:
                    date = el.attrib["time"]
                if el.tag.endswith("Cube") and "currency" in el.attrib and "rate" in el.attrib:
                    rates[el.attrib["currency"].upper()] = float(el.attrib["rate"])
        else:
            raise CalcError("Unknown rate source.")
    except CalcError:
        raise
    except Exception as e:                                       # noqa: BLE001 - whatever a broken answer looks like
        raise CalcError("The exchange rates could not be read.") from e
    rates["EUR"] = 1.0
    if len(rates) < 10 or "USD" not in rates:
        raise CalcError("The exchange rates were incomplete.")
    return date, rates


class Rates:
    """The exchange rates: fetched from a public feed (no key), kept on disk, and a built-in table when there never was a connection."""

    def __init__(self, path, fetch=None, now=time.time):
        self.path = path
        self.fetch = fetch
        self.now = now
        self.rates = dict(BUILTIN_RATES)
        self.date = BUILTIN_DATE
        self.source = "built-in table (approximate)"
        self.fetched = 0.0
        self.live = False                                        # True once real rates (fetched now or kept from before) are used
        self.load()

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                raw = json.load(f)
            rates = {k: float(v) for k, v in raw["rates"].items() if isinstance(v, (int, float)) and v > 0}
            if "EUR" in rates and "USD" in rates and len(rates) >= 10:
                self.rates, self.date = rates, str(raw.get("date", ""))
                self.source, self.fetched, self.live = str(raw.get("source", "saved rates")), float(raw.get("fetched", 0)), True
                return True
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return False

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"date": self.date, "source": self.source, "fetched": self.fetched, "rates": self.rates}, f)
            os.replace(tmp, self.path)
        except OSError:
            pass

    def stale(self):
        return not self.live or self.now() - self.fetched > RATE_MAX_AGE

    def refresh(self, force=False):
        """Fetch new rates when the ones we have are old (or force). Returns True when new rates came in. Never raises: on failure the old ones stay."""
        if not force and not self.stale():
            return False
        if self.fetch is None:
            return False
        last = None
        for name, url, kind in RATE_SOURCES:
            try:
                date, rates = parse_rates(kind, self.fetch(url))
            except Exception as e:                               # noqa: BLE001 - offline, blocked, 404, broken: try the next one
                last = e
                continue
            self.rates, self.date, self.source = rates, date, name
            self.fetched, self.live = self.now(), True
            self.save()
            return True
        self.error = last
        return False

    def codes(self):
        return sorted(c for c in self.rates if c in CURRENCY_NAMES)

    def convert(self, amount, src, dst):
        src, dst = src.upper(), dst.upper()
        if src not in self.rates or dst not in self.rates:
            raise CalcError("I don't know that currency.")
        return amount / self.rates[src] * self.rates[dst]

    def status(self):
        """One line for under the converter: where the rates are from, and from which day."""
        if not self.live:
            return "No internet yet: these are rough built-in rates from %s. They update by themselves when you are online." % self.date
        return "Rates of %s from %s." % (self.date or "today", self.source)


def currency_label(code):
    name = CURRENCY_NAMES.get(code, code)
    return "%s - %s" % (code, name)


# ================================================================================================ dates
import calendar
import datetime as _dt

MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
_MONTH_KEYS = {m.lower(): i + 1 for i, m in enumerate(MONTHS)}
_MONTH_KEYS.update({m[:3].lower(): i + 1 for i, m in enumerate(MONTHS)})
_MONTH_KEYS["sept"] = 9


def parse_date(text, today=None):
    """A date from what was typed: 2026-12-19, 19/12/2026 (day first), 19 Dec 2026, Dec 19 2026, 19 December 2026, today, tomorrow,
    yesterday. Raises CalcError (with a message to show) when it is not a real date."""
    today = today or _dt.date.today()
    t = (text or "").strip().lower().replace(",", " ")
    t = re.sub(r"\s+", " ", t)
    if not t:
        raise CalcError("Type a date, like 2026-12-19 or 19 Dec 2026.")
    if t in ("today", "now"):
        return today
    if t == "tomorrow":
        return today + _dt.timedelta(days=1)
    if t == "yesterday":
        return today - _dt.timedelta(days=1)
    y = m = d = None
    mt = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", t)
    if mt:
        y, m, d = int(mt.group(1)), int(mt.group(2)), int(mt.group(3))
    else:
        mt = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", t)
        if mt:
            d, m, y = int(mt.group(1)), int(mt.group(2)), int(mt.group(3))          # day first
        else:
            mt = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)? ([a-z]+) (\d{4})", t)
            if mt and mt.group(2) in _MONTH_KEYS:
                d, m, y = int(mt.group(1)), _MONTH_KEYS[mt.group(2)], int(mt.group(3))
            else:
                mt = re.fullmatch(r"([a-z]+) (\d{1,2})(?:st|nd|rd|th)? (\d{4})", t)
                if mt and mt.group(1) in _MONTH_KEYS:
                    m, d, y = _MONTH_KEYS[mt.group(1)], int(mt.group(2)), int(mt.group(3))
    if y is None:
        raise CalcError("I can't read \"%s\" as a date. Try 2026-12-19 or 19 Dec 2026." % (text or "").strip())
    try:
        return _dt.date(y, m, d)
    except ValueError:
        raise CalcError("%s is not a real date." % (text or "").strip()) from None


def format_iso(d):
    return "%04d-%02d-%02d" % (d.year, d.month, d.day)


def format_date(d):
    return "%s %d %s %d" % (d.strftime("%A"), d.day, MONTHS[d.month - 1], d.year)


def add_months(d, months):
    """d moved by whole months; the day is kept, or the last day of the month when that month is shorter (31 Jan + 1 month = 28/29 Feb)."""
    idx = d.year * 12 + (d.month - 1) + int(months)
    y, m = divmod(idx, 12)
    if not 1 <= y + 0 <= 9999:
        raise CalcError("That date is too far away.")
    return _dt.date(y, m + 1, min(d.day, calendar.monthrange(y, m + 1)[1]))


def business_days_between(a, b):
    """Weekdays (Mon - Fri) from a up to but not including b (negative when b is before a)."""
    if b < a:
        return -business_days_between(b, a)
    days = (b - a).days
    full, extra = divmod(days, 7)
    n = full * 5
    wd = a.weekday()
    for k in range(extra):
        if (wd + k) % 7 < 5:
            n += 1
    return n


def add_business_days(d, n):
    """d moved by n weekdays (Saturdays and Sundays are skipped); n may be negative."""
    step = 1 if n >= 0 else -1
    left = abs(int(n))
    try:
        while left:
            d += _dt.timedelta(days=step)
            if d.weekday() < 5:
                left -= 1
    except OverflowError:
        raise CalcError("That date is too far away.") from None
    return d


def date_diff(a, b, include_last=False):
    """How far apart two dates are, as numbers: days (b - a, signed, +1 day if the last day counts too), the same as weeks and days,
    the calendar way (years, months, days - the way an age is told), and the weekdays in between."""
    sign = 1 if b >= a else -1
    lo, hi = (a, b) if sign > 0 else (b, a)
    days = (hi - lo).days + (1 if include_last else 0)
    # years / months / days: the biggest whole steps first
    years = hi.year - lo.year
    if add_months(lo, years * 12) > hi:
        years -= 1
    months = (hi.year - lo.year) * 12 + hi.month - lo.month - years * 12
    if add_months(lo, years * 12 + months) > hi:
        months -= 1
    rest = (hi - add_months(lo, years * 12 + months)).days + (1 if include_last else 0)
    return {"days": sign * days, "abs_days": days, "weeks": days // 7, "extra_days": days % 7, "years": years, "months": months,
            "rest_days": rest, "business_days": abs(business_days_between(lo, hi + _dt.timedelta(days=1 if include_last else 0))),
            "before": sign < 0}


def date_add(d, years=0, months=0, weeks=0, days=0, subtract=False, business=False):
    """d plus (or minus) a span. Years and months go first (clamped to the end of a short month), then weeks and days. With
    business=True the weeks and days count weekdays only."""
    k = -1 if subtract else 1
    out = add_months(d, k * (int(years) * 12 + int(months)))
    n = k * (int(weeks) * 7 + int(days))
    if business:
        n = k * (int(weeks) * 5 + int(days))
        return add_business_days(out, n)
    try:
        return out + _dt.timedelta(days=n)
    except OverflowError:
        raise CalcError("That date is too far away.") from None


def describe_diff(diff):
    """The answer of date_diff as plain sentences (a list of lines)."""
    n = diff["abs_days"]
    lines = ["%s day%s" % (format(n, ","), "" if n == 1 else "s") + (" (the first one before the second)" if diff["before"] and n else "")]
    if n >= 7:
        lines.append("%d week%s and %d day%s" % (diff["weeks"], "" if diff["weeks"] == 1 else "s", diff["extra_days"], "" if diff["extra_days"] == 1 else "s"))
    parts = []
    for val, word in ((diff["years"], "year"), (diff["months"], "month"), (diff["rest_days"], "day")):
        if val:
            parts.append("%d %s%s" % (val, word, "" if val == 1 else "s"))
    if parts and (diff["years"] or diff["months"]):
        lines.append(", ".join(parts))
    lines.append("%s working day%s (Monday to Friday)" % (format(diff["business_days"], ","), "" if diff["business_days"] == 1 else "s"))
    return lines


# ================================================================================================ measuring a picture
LENGTH_UNITS = {"mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0, "in": 0.0254, "ft": 0.3048, "yd": 0.9144, "mi": 1609.344}
SCALE_MODES = ("line", "pixels", "map")


def pixel_distance(p, q):
    return math.hypot(q[0] - p[0], q[1] - p[1])


def path_length(points):
    """The length (in pixels) of the line that goes through the points."""
    return sum(pixel_distance(points[i], points[i + 1]) for i in range(len(points) - 1))


def polygon_area(points):
    """The area (pixels squared) of the shape the points make (shoelace formula; the last point joins the first)."""
    if len(points) < 3:
        return 0.0
    s = 0.0
    for i, (x1, y1) in enumerate(points):
        x2, y2 = points[(i + 1) % len(points)]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def polygon_perimeter(points):
    if len(points) < 2:
        return 0.0
    return path_length(points) + (pixel_distance(points[-1], points[0]) if len(points) > 2 else 0.0)


def angle_at(a, b, c):
    """The angle (degrees, 0 to 180) at b between the lines to a and to c."""
    v1, v2 = (a[0] - b[0], a[1] - b[1]), (c[0] - b[0], c[1] - b[1])
    n1, n2 = math.hypot(*v1), math.hypot(*v2)
    if n1 == 0 or n2 == 0:
        return 0.0
    cos = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)))
    return math.degrees(math.acos(cos))


class Scale:
    """How big a pixel of the picture is: `per_pixel` metres. Built from a line of known length (calibrate), from pixels per unit (from_pixels)
    or from a map scale like 1:25000 together with the picture's dots per inch (from_map)."""

    def __init__(self, per_pixel=None, label=""):
        self.per_pixel = per_pixel                               # metres per pixel (None = no scale yet)
        self.label = label

    @staticmethod
    def _unit(unit):
        if unit not in LENGTH_UNITS:
            raise CalcError("I don't know the unit \"%s\"." % unit)
        return LENGTH_UNITS[unit]

    @classmethod
    def calibrate(cls, p, q, length, unit):
        """The line from p to q on the picture is `length` `unit` long in real life."""
        if not length or length <= 0:
            raise CalcError("The length must be more than zero.")
        px = pixel_distance(p, q)
        if px < 1:
            raise CalcError("Draw a longer line first: the two points are on top of each other.")
        return cls(length * cls._unit(unit) / px, "%s %s = %.1f pixels" % (format_number(length), unit, px))

    @classmethod
    def from_pixels(cls, pixels, length, unit):
        """`pixels` pixels are `length` `unit` in real life."""
        if not pixels or pixels <= 0 or not length or length <= 0:
            raise CalcError("Both numbers must be more than zero.")
        return cls(length * cls._unit(unit) / pixels, "%s pixels = %s %s" % (format_number(pixels), format_number(length), unit))

    @classmethod
    def from_map(cls, ratio, dpi):
        """A map or plan drawn at 1:`ratio`, and the picture has `dpi` pixels per inch."""
        if not ratio or ratio <= 0 or not dpi or dpi <= 0:
            raise CalcError("The scale and the dots per inch must be more than zero.")
        return cls(0.0254 / dpi * ratio, "1:%s at %s dpi" % (format_number(ratio), format_number(dpi)))

    @property
    def ready(self):
        return bool(self.per_pixel) and self.per_pixel > 0

    def length(self, pixels, unit):
        if not self.ready:
            raise CalcError("Set the scale first.")
        return pixels * self.per_pixel / self._unit(unit)

    def area(self, pixels2, unit):
        if not self.ready:
            raise CalcError("Set the scale first.")
        return pixels2 * (self.per_pixel / self._unit(unit)) ** 2


def best_unit(metres, system="metric"):
    """The unit that suits a length in metres: ('mm'|'cm'|'m'|'km' or 'in'|'ft'|'yd'|'mi', value)."""
    m = abs(metres)
    if system == "imperial":
        ft = m / 0.3048
        if m >= 1609.344:
            return "mi", metres / 1609.344
        if ft >= 3:
            return "ft", metres / 0.3048
        return "in", metres / 0.0254
    if m >= 1000:
        return "km", metres / 1000
    if m >= 1:
        return "m", metres
    if m >= 0.01:
        return "cm", metres * 100
    return "mm", metres * 1000
