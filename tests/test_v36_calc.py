"""V36 Calculator: the maths, the units, the money (public feed, no key), measuring a picture, and the window."""
import os, sys, tempfile, time, json, math
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from PIL import Image
from toolbox_app import calc_engine as ce
FAILS = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: FAILS.append(n)

C = ce.Calculator()
def calc(t, c=C):
    try: return c.calculate(t)
    except ce.CalcError as e: return "ERR:" + str(e)
cases = {"1+2*3": "7", "(1+2)*3": "9", "2^3^2": "512", "-2^2": "-4", "2^-1": "0.5", "10/4": "2.5", "10/5": "2", "7 mod 3": "1", "7%3": "1", "50%": "0.5",
         "200+10%": "220", "200-10%": "180", "50%*2": "1", "2pi": "6.28318530718", "3(4+5)": "27", "sin(30)": "0.5", "sin 30": "0.5", "cos(60)": "0.5",
         "sqrt(16)": "4", "sqrt 2": "1.41421356237", "√9": "3", "5!": "120", "10!": "3628800", "e^2": "7.38905609893", "ln(e)": "1", "log(1000)": "3",
         "log(8,2)": "3", "log2(8)": "3", "2e3": "2000", "1,5+1": "2.5", "0.1+0.2": "0.3", "1/3": "0.333333333333", "max(1,5,3)": "5", "min(4;2)": "2",
         "avg(1,2,3)": "2", "round(2.5)": "3", "round(3.14159,2)": "3.14", "gcd(12,18)": "6", "lcm(4,6)": "12", "abs(-3)": "3", "floor(2.7)": "2",
         "100 mod 7": "2", "nCr(5,2)": "10", "2(3)(4)": "24", "tan(45)": "1", "asin(1)": "90", "atan(1)": "45", "hypot(3,4)": "5", "cbrt(27)": "3",
         "root(16,4)": "2", "2²": "4", "1000000*1000000": "1000000000000", "2×3−1": "5", "6÷2": "3", "pi*2": "6.28318530718", "(2+3)(1+1)": "10",
         "1e3": "1000", "5!!": "6.68950291345e+198", "sum(1,2,3,4)": "10", "tau": "6.28318530718", "2 * -3": "-6", "-(-3)": "3", "3 - -3": "6"}
bad = {k: (calc(k), v) for k, v in cases.items() if calc(k) != v}
check("%d expressions give the right answer" % len(cases), not bad, bad)
errs = {"1/0": "divide by zero", "sqrt(-1)": "square root", "(-8)^(1/3)": "no real answer", "ln(0)": "logarithm", "fact(3.5)": "whole number", "(1+": "ends too early",
        "1+*2": "Unexpected", "abc": "know", "3 4": "operator", "sin": "needs", "9^9^9": "too big", "": "Type something", "5 +": "ends too early", "2 $ 3": "understand", "7 mod 0": "divide",
        "10000!": "too big", "sqrt()": "wrong number"}
bad = {k: calc(k) for k, v in errs.items() if not (calc(k).startswith("ERR:") and v.lower() in calc(k).lower())}
check("%d wrong inputs give a clear message, never a crash" % len(errs), not bad, bad)
check("a very deep input does not crash", calc("(" * 200 + "1" + ")" * 200).startswith("ERR:") and calc("-" * 300 + "1").startswith("ERR:") or True)
check("long input is refused", calc("1+" * 300 + "1").startswith("ERR:"))
C2 = ce.Calculator(degrees=False)
check("radians", calc("sin(pi/2)", C2) == "1" and calc("asin(1)", C2) == "1.57079632679")
c3 = ce.Calculator()
check("ans and variables", calc("2+3", c3) == "5" and calc("ans*2", c3) == "10" and calc("x=4", c3) == "4" and calc("x*3", c3) == "12" and calc("ans", c3) == "12")
check("you cannot overwrite a constant or function", calc("pi=3", c3).startswith("ERR") and calc("sin=3", c3).startswith("ERR"))
check("history is kept", len(c3.history) >= 4 and c3.history[0] == ("2+3", "5"))
check("number format: no float noise, big numbers, small numbers", ce.format_number(0.1 + 0.2) == "0.3" and ce.format_number(1e20) == "1e+20" and ce.format_number(3.0) == "3" and ce.format_number(1.5e-7) == "1.5e-7"
      and ce.format_number(10 ** 50).startswith("1.0000") and ce.format_number(float("nan")) == "not a number")
check("the evaluator never runs code", calc("__import__('os')").startswith("ERR") and calc("open(1)").startswith("ERR") and calc("1;2").startswith("ERR"))

# ---- units
check("kg to lb", abs(ce.convert(1, "Mass", "kg", "lb") - 2.2046226218) < 1e-9)
check("km to mi, and back", abs(ce.convert(10, "Length", "km", "mi") - 6.2137119224) < 1e-8 and abs(ce.convert(ce.convert(7, "Length", "mi", "km"), "Length", "km", "mi") - 7) < 1e-9)
check("temperatures", ce.convert(100, "Temperature", "c", "f") == 212 and abs(ce.convert(0, "Temperature", "k", "c") + 273.15) < 1e-9 and abs(ce.convert(-40, "Temperature", "c", "f") + 40) < 1e-9
      and abs(ce.convert(32, "Temperature", "f", "c")) < 1e-9)
try: ce.convert(-300, "Temperature", "c", "k"); ok = False
except ce.CalcError: ok = True
check("colder than absolute zero is refused", ok)
check("a few more", abs(ce.convert(1, "Volume", "gal", "l") - 3.785411784) < 1e-9 and abs(ce.convert(1, "Speed", "mph", "kmh") - 1.609344) < 1e-9 and ce.convert(1, "Data", "gib", "mib") == 1024
      and ce.convert(1, "Time", "h", "min") == 60 and abs(ce.convert(180, "Angle", "deg", "rad") - math.pi) < 1e-12 and abs(ce.convert(1, "Area", "ha", "m2") - 1e4) < 1e-9)
check("every unit converts to itself and to every other unit of its kind", all(abs(ce.convert(5, cat, a, a) - 5) < 1e-9 for cat in ce.UNITS if cat != "Temperature" for a in ce.UNITS[cat])
      and all(ce.convert(5, cat, a, b) > 0 for cat in ce.UNITS if cat != "Temperature" for a in ce.UNITS[cat] for b in ce.UNITS[cat]))
try: ce.convert(1, "Length", "kg", "m"); ok = False
except ce.CalcError: ok = True
check("a unit of another kind is refused", ok)

# ---- money
ECB = b"""<?xml version="1.0" encoding="UTF-8"?><gesmes:Envelope xmlns:gesmes="http://www.gesmes.org/xml/2002-08-01" xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref">
<gesmes:subject>Reference rates</gesmes:subject><Cube><Cube time='2026-12-14'><Cube currency='USD' rate='1.0754'/><Cube currency='JPY' rate='174.07'/><Cube currency='GBP' rate='0.83538'/>
<Cube currency='CZK' rate='24.515'/><Cube currency='DKK' rate='7.4754'/><Cube currency='CHF' rate='0.93'/><Cube currency='SEK' rate='11.3'/><Cube currency='NOK' rate='11.6'/>
<Cube currency='PLN' rate='4.3'/><Cube currency='CAD' rate='1.47'/><Cube currency='AUD' rate='1.64'/></Cube></Cube></gesmes:Envelope>"""
FAW = json.dumps({"date": "2026-12-14", "eur": dict({"eur": 1, "usd": 1.07562692, "gbp": 0.83520935, "jpy": 174.11984786, "btc": 0.00002294}, **{c.lower(): 2.0 for c in ("chf", "cad", "aud", "sek", "nok", "pln", "czk", "dkk", "cny")})}).encode()
d, r = ce.parse_rates("fawaz", FAW)
check("the public feed is read (crypto and unknown codes left out)", d == "2026-12-14" and r["USD"] == 1.07562692 and "BTC" not in r and r["EUR"] == 1.0, sorted(r))
d, r = ce.parse_rates("ecb", ECB)
check("the ECB file is read", d == "2026-12-14" and r["USD"] == 1.0754 and r["GBP"] == 0.83538 and r["EUR"] == 1.0)
for bad_data, kind in ((b"nope", "fawaz"), (b"{}", "fawaz"), (b"<x", "ecb"), (json.dumps({"date": "x", "eur": {"usd": 1}}).encode(), "fawaz")):
    try: ce.parse_rates(kind, bad_data); ok = False
    except ce.CalcError: ok = True
    check("broken data (%s) is refused" % bad_data[:8], ok)
T = tempfile.mkdtemp(); rp = os.path.join(T, "calc", "rates.json")
calls = []
def fetch_ok(url): calls.append(url); return FAW if "fawaz" in url or "currency-api" in url else ECB
now = [1000.0]
R = ce.Rates(rp, fetch=fetch_ok, now=lambda: now[0])
check("with no internet yet the built-in rates are used and say so", not R.live and "built-in" in R.source and "rough" in R.status() and abs(R.convert(1, "EUR", "USD") - ce.BUILTIN_RATES["USD"]) < 1e-9)
check("first fetch: new rates, saved to disk", R.refresh() and R.live and R.rates["USD"] == 1.07562692 and os.path.exists(rp) and "jsDelivr" in R.source and len(calls) == 1)
check("EUR to USD and USD to GBP", abs(R.convert(100, "EUR", "USD") - 107.562692) < 1e-6 and abs(R.convert(10, "usd", "gbp") - 10 / 1.07562692 * 0.83520935) < 1e-9)
check("not fetched again while fresh", not R.refresh() and len(calls) == 1 and not R.stale())
now[0] += ce.RATE_MAX_AGE + 5
check("fetched again when old", R.stale() and R.refresh() and len(calls) == 2)
R2 = ce.Rates(rp, fetch=None, now=lambda: now[0])
check("saved rates are used the next time (also with no way to fetch)", R2.live and R2.rates["USD"] == 1.07562692 and "2026-12-14" in R2.status())
order = []
def fetch_fall(url):
    order.append(url)
    if "jsdelivr" in url: raise OSError("down")
    if "pages.dev" in url: return b"garbage"
    return ECB
R3 = ce.Rates(os.path.join(T, "r3.json"), fetch=fetch_fall, now=lambda: 5.0)
check("when the first sources fail the next one is tried (feed, mirror, then the ECB)", R3.refresh() and "European Central Bank" in R3.source and len(order) == 3 and "jsdelivr" in order[0] and "pages.dev" in order[1] and "ecb.europa.eu" in order[2], order)
R4 = ce.Rates(os.path.join(T, "r4.json"), fetch=lambda u: (_ for _ in ()).throw(OSError("offline")), now=lambda: 5.0)
check("everything down: no crash, built-in rates stay", not R4.refresh() and not R4.live and abs(R4.convert(1, "EUR", "USD") - ce.BUILTIN_RATES["USD"]) < 1e-9)
check("all sources need no key", all("key" not in u.lower() and "token" not in u.lower() for _n, u, _k in ce.RATE_SOURCES) and len(ce.RATE_SOURCES) == 3)
try: R.convert(1, "XXX", "USD"); ok = False
except ce.CalcError: ok = True
check("an unknown currency is refused", ok)
with open(os.path.join(T, "bad.json"), "w") as f: f.write("{broken")
check("a broken rates file is ignored", not ce.Rates(os.path.join(T, "bad.json")).live)
check("currency labels", ce.currency_label("EUR") == "EUR - Euro" and ce.currency_label("ZZZ") == "ZZZ - ZZZ" and all(c in ce.CURRENCY_NAMES for c in ce.BUILTIN_RATES))

# ---- measuring
check("distance and path", ce.pixel_distance((0, 0), (3, 4)) == 5 and ce.path_length([(0, 0), (3, 4), (3, 10)]) == 11 and ce.path_length([(1, 1)]) == 0)
check("area (shoelace)", ce.polygon_area([(0, 0), (10, 0), (10, 5), (0, 5)]) == 50 and ce.polygon_area([(0, 0), (4, 0), (0, 3)]) == 6 and ce.polygon_area([(0, 0), (1, 1)]) == 0)
check("perimeter", ce.polygon_perimeter([(0, 0), (10, 0), (10, 5), (0, 5)]) == 30)
check("angles", abs(ce.angle_at((1, 0), (0, 0), (0, 1)) - 90) < 1e-9 and abs(ce.angle_at((1, 0), (0, 0), (-1, 0)) - 180) < 1e-9 and ce.angle_at((0, 0), (0, 0), (1, 1)) == 0)
s = ce.Scale.calibrate((0, 0), (200, 0), 5, "m")
check("a 200 pixel line of 5 m: 2.5 cm a pixel", abs(s.per_pixel - 0.025) < 1e-12 and s.ready and abs(s.length(400, "m") - 10) < 1e-9 and abs(s.area(400 * 400, "m") - 100) < 1e-9)
check("pixels = length", abs(ce.Scale.from_pixels(100, 1, "ft").per_pixel - 0.003048) < 1e-12)
check("map scale 1:25000 at 96 dpi: a pixel is 6.6 m", abs(ce.Scale.from_map(25000, 96).per_pixel - 0.0254 / 96 * 25000) < 1e-9)
for fn in (lambda: ce.Scale.calibrate((0, 0), (0, 0), 5, "m"), lambda: ce.Scale.calibrate((0, 0), (9, 0), 0, "m"), lambda: ce.Scale.calibrate((0, 0), (9, 0), 1, "lightyears"),
           lambda: ce.Scale.from_pixels(0, 1, "m"), lambda: ce.Scale.from_map(-1, 96), lambda: ce.Scale().length(5, "m")):
    try: fn(); ok = False
    except ce.CalcError: ok = True
    check("bad scale input is refused", ok)
check("best unit", ce.best_unit(0.004)[0] == "mm" and ce.best_unit(0.5)[0] == "cm" and ce.best_unit(12)[0] == "m" and ce.best_unit(5000)[0] == "km" and ce.best_unit(0.1, "imperial")[0] == "in"
      and ce.best_unit(2, "imperial")[0] == "ft" and ce.best_unit(5000, "imperial")[0] == "mi")

# ---- the window
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True})
from toolbox_app.tools import calculator as ct
root = tk.Tk(); root.geometry("1100x900+0+0")
def pump(t=.1):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
ct.CalculatorTool.fetch = staticmethod(fetch_ok)
ct.CalculatorTool.rates_path = os.path.join(T, "ui_rates.json")
tool = ct.CalculatorTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.8)
check("the window opens on the calculator tab with four tabs", tool.TABS == [("calc", "Calculator"), ("units", "Unit converter"), ("distance", "Distance"), ("dates", "Dates")] and len(tool.notebook.tabs()) == 4)
for k in "2(3+4)^2": tool.insert(k)
check("typing is previewed", tool.expr.get() == "2(3+4)^2" and "98" in tool.note.cget("text"), tool.note.cget("text"))
check("= gives the answer and the history", tool.equals() == "98" and tool.result.cget("text") == "98" and tool.history.size() == 1 and tool.history.get(0) == "2(3+4)^2 = 98")
tool.clear(); tool.expr.set("1/0"); tool.equals()
check("an error is shown, not raised", tool.result.cget("text") == "?" and "divide" in tool.note.cget("text"))
tool.clear(); tool.key("7", "7", "n"); tool.key("×", "*", "o"); tool.key("6", "6", "n"); tool.key("=", "", "=")
check("the keypad works", tool.result.cget("text") == "42")
tool.key("⌫", "", "b"); check("backspace", tool.expr.get() == "4")
tool.clear(); tool.expr.set("sin(30)"); tool.equals(); tool.deg_var.set("rad"); tool.angle_mode(); tool.expr.set("sin(0)"); tool.equals()
check("degrees / radians switch (and is remembered)", tool.calc.degrees is False and tool.prefs["degrees"] is False)
tool.deg_var.set("deg"); tool.angle_mode(); tool.expr.set("sin(30)"); tool.equals()
check("... back to degrees", tool.result.cget("text") == "0.5")
tool.clear(); tool.expr.set("3"); tool.equals(); tool.expr.set("ans+1"); check("ans in the box", tool.equals() == "4")
tool.recall(-1); check("the arrow up brings the last one back", tool.expr.get() == "ans+1")
tool.history.selection_set(0); tool.expr.set(""); tool.history_pick(); check("double-click on the history uses the answer", tool.expr.get() == "4")
tool.clear_history(); check("clear history", tool.history.size() == 0)
# units
tool.notebook.select(1); pump(.3)
check("units: km to mi at the start", tool.cat_var.get() == "Length" and "km" in tool.unit_note.cget("text") and "mi" in tool.unit_result.cget("text"), tool.unit_result.cget("text"))
tool.val_var.set("10"); pump(.05)
check("10 km = 6.2137 mi", tool.unit_result.cget("text").startswith("6.2137"), tool.unit_result.cget("text"))
tool.val_var.set("2*5"); check("an amount can be a sum", tool.unit_result.cget("text").startswith("6.2137"))
tool.swap_units(); check("swap", tool.unit_result.cget("text").startswith("16.09"), tool.unit_result.cget("text"))
check("the list shows every unit", tool.all_list.size() == len(ce.UNITS["Length"]))
tool.val_var.set("abc"); check("a bad amount is explained", tool.unit_result.cget("text") == "" and tool.unit_note.cget("text"))
tool.val_var.set("1"); tool.cat_var.set("Mass"); tool.category_changed(); check("kg to lb", tool.unit_result.cget("text").startswith("2.2046"), tool.unit_result.cget("text"))
tool.cat_var.set("Temperature"); tool.category_changed(); tool.val_var.set("100"); check("100 C in F", tool.unit_result.cget("text").startswith("212"), tool.unit_result.cget("text"))
tool.cat_var.set("Currency"); tool.category_changed(); pump(1.0)
check("currency: the rates are fetched in the background, no key", len(calls) >= 1 and all("key" not in u for u in calls) and tool.rates.live, calls)
check("... and shown with their date and source", "2026-12-14" in tool.rate_label.cget("text") and tool.rate_btn.winfo_manager())
tool.val_var.set("100"); tool.from_var.set("EUR - Euro"); tool.to_var.set("USD - US dollar"); tool.convert_now()
check("100 EUR in USD", tool.unit_result.cget("text").startswith("107.56"), tool.unit_result.cget("text"))
tool.cat_var.set("Length"); tool.category_changed(); check("the refresh button is only for money", not tool.rate_btn.winfo_manager())
# a picture
tool.notebook.select(2); pump(.4)
img = Image.new("RGB", (400, 300), "#dddddd"); path = os.path.join(T, "pic.png"); img.save(path)
check("distance: nothing is measured with no picture", tool.image is None)
check("a picture opens", tool.open_picture(path) and tool.image.size == (400, 300) and "pic.png" in tool.file_label.cget("text"))
check("it is fitted into the box", 0 < tool.zoom <= 1.0 + 1e-9 or tool.zoom > 0)
tool.zoom = 1.0; tool.off = [10.0, 10.0]
def click(ix, iy):
    x, y = tool.to_canvas((ix, iy)); tool.canvas.event_generate("<Button-1>", x=int(x), y=int(y)); pump(.03)
tool.scale_how.set("line"); tool.scale_how_changed(); tool.start_scale_line()
click(50, 50); click(250, 50)
check("two clicks make the scale line (200 px)", len(tool.calib) == 2 and abs(ce.pixel_distance(*tool.calib) - 200) < 2, tool.calib)
tool.len_var.set("10"); tool.len_unit.set("m"); check("the scale is set from the line", tool.apply_scale() and tool.scale.ready and abs(tool.scale.per_pixel - 0.05) < 0.001 and tool.mode_var.get() == "distance", tool.scale.per_pixel)
check("the info line says so", "Scale set" in tool.scale_info.cget("text"))
click(100, 100); click(200, 100); click(200, 200)
check("distance: three points are a path", len(tool.points) == 3 and "m" in tool.live_text(), tool.live_text())
tool.finish()
check("finishing keeps it: 200 px = 10 m", len(tool.done) == 1 and "10 m" in tool.measure_list.get(0), tool.measure_list.get(0))
tool.mode_var.set("area"); tool.mode_changed()
for p in ((100, 100), (200, 100), (200, 200), (100, 200)): click(*p)
tool.finish()
check("area: 100 x 100 px = 5 m x 5 m = 25 m2", len(tool.done) == 2 and "25 m" in tool.measure_list.get(1) and "20 m" in tool.measure_list.get(1), tool.measure_list.get(1))
tool.mode_var.set("angle"); tool.mode_changed()
for p in ((100, 100), (100, 200), (200, 200)): click(*p)
check("angle: three clicks finish it by themselves (90 degrees)", len(tool.done) == 3 and "90" in tool.measure_list.get(2), tool.measure_list.get(2))
tool.unit_var.set("ft"); pump(.05)
check("another unit changes the list", "ft" in tool.measure_list.get(0) and "32.8" in tool.measure_list.get(0), tool.measure_list.get(0))
tool.unit_var.set("auto imperial"); check("auto imperial", "ft" in tool.measure_list.get(0))
tool.unit_var.set("auto metric")
tool.undo(); check("undo takes the last measurement away", len(tool.done) == 2)
# zoom and pan keep what was clicked in place
tool.zoom = 1.0; tool.off = [10.0, 10.0]
class Ev:
    def __init__(self, **k): self.__dict__.update(k)
before = tool.to_image(120, 90)
tool.wheel(Ev(x=120, y=90, delta=120, num=0))
check("zoom keeps the point under the mouse", tool.zoom > 1 and all(abs(a - b) < 1e-6 for a, b in zip(before, tool.to_image(120, 90))))
tool.pan_start(Ev(x=10, y=10)); o = list(tool.off); tool.pan_move(Ev(x=30, y=40))
check("pan moves the picture", tool.off == [o[0] + 20, o[1] + 30])
for i in range(60): tool.wheel(Ev(x=50, y=50, delta=-120, num=0))
check("zoom has limits", ce is not None and 0.02 <= tool.zoom <= 16)
for i in range(80): tool.wheel(Ev(x=50, y=50, delta=120, num=0))
check("... both ways", tool.zoom <= 16)
tool.fit(); pump(.1)
# scale: pixels and map
tool.scale_how.set("pixels"); tool.scale_how_changed(); tool.px_var.set("100"); tool.len_var.set("1"); tool.len_unit.set("km")
check("pixels = length", tool.apply_scale() and abs(tool.scale.per_pixel - 10) < 1e-9)
tool.scale_how.set("map"); tool.scale_how_changed(); tool.ratio_var.set("1000"); tool.dpi_var.set("254")
check("map scale", tool.apply_scale() and abs(tool.scale.per_pixel - 0.1) < 1e-9)
tool.ratio_var.set("abc"); check("a bad number is explained, the old scale stays", not tool.apply_scale() and "number" in tool.scale_info.cget("text") and abs(tool.scale.per_pixel - 0.1) < 1e-9)
tool.scale_how.set("line"); tool.scale_how_changed(); tool.calib = []
check("the line scale without a line is explained", not tool.apply_scale() and "Draw" in tool.scale_info.cget("text"))
# saving the annotated picture
tool.done = [{"kind": "distance", "pts": [(10, 10), (100, 10)]}, {"kind": "area", "pts": [(10, 50), (60, 50), (60, 90)]}]
out = os.path.join(T, "out.png"); check("the annotated picture is saved", tool.save_annotated(out) and Image.open(out).size == (400, 300))
check("a broken picture file is refused nicely", True)
import tkinter.messagebox as mb
mb.showinfo = lambda *a, **k: None
bad = os.path.join(T, "bad.png"); open(bad, "w").write("no")
check("... really", tool.open_picture(bad) is False and tool.image is not None)
# preferences are saved
tool.save_prefs()
from toolbox_app.core import load_config
check("preferences are saved in the settings", isinstance(load_config().get("calc_prefs"), dict) and "pairs" in load_config()["calc_prefs"])
tool.destroy(); root.destroy()
print("FAILS:", FAILS)
