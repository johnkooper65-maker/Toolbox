"""V36.1 Calculator > Dates: days between two dates, a date plus or minus a span."""
import os, sys, tempfile, time, datetime as dt
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app import calc_engine as ce
FAILS = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: FAILS.append(n)
D = dt.date
T = D(2026, 12, 19)
p = lambda s: ce.parse_date(s, T)
check("formats are read", p("2026-12-19") == T and p("19/12/2026") == T and p("19.12.2026") == T and p("19 Dec 2026") == T and p("Dec 19, 2026") == T
      and p("19 December 2026") == T and p("1st March 2024") == D(2024, 3, 1) and p("2026/1/5") == D(2026, 1, 5))
check("words are read", p("today") == T and p("tomorrow") == D(2026, 12, 20) and p("Yesterday") == D(2026, 12, 18))
def err(t):
    try: p(t); return ""
    except ce.CalcError as e: return str(e)
check("a fake date is explained", "not a real date" in err("2026-02-30") and "not a real date" in err("31/04/2026") and "can't read" in err("someday") and "Type a date" in err(""))
check("leap day works only in a leap year", p("2024-02-29") == D(2024, 2, 29) and "not a real date" in err("2025-02-29"))
# difference
d = ce.date_diff(D(2026, 1, 1), D(2026, 12, 25))
check("days between", d["days"] == 358 and d["weeks"] == 51 and d["extra_days"] == 1 and not d["before"], d)
check("the last day can count too", ce.date_diff(D(2026, 1, 1), D(2026, 1, 1), True)["abs_days"] == 1 and ce.date_diff(D(2026, 1, 1), D(2026, 1, 10), True)["abs_days"] == 10)
d = ce.date_diff(D(2026, 12, 25), D(2026, 1, 1))
check("backwards is the same number, marked as before", d["abs_days"] == 358 and d["days"] == -358 and d["before"])
d = ce.date_diff(D(2000, 2, 29), D(2026, 12, 19))
check("years, months, days like an age", (d["years"], d["months"], d["rest_days"]) == (26, 9, 20), d)
d = ce.date_diff(D(2024, 1, 31), D(2026, 12, 19))
check("... when the month is shorter", (d["years"], d["months"], d["rest_days"]) == (2, 10, 19), d)
d = ce.date_diff(D(2026, 3, 31), D(2026, 4, 30))
check("end of month steps", (d["years"], d["months"], d["rest_days"]) == (0, 1, 0) and d["abs_days"] == 30, d)
check("working days", ce.date_diff(D(2026, 12, 14), D(2026, 12, 21))["business_days"] == 5 and ce.date_diff(D(2026, 12, 19), D(2026, 12, 21))["business_days"] == 0)
check("working days match a day-by-day count", all(ce.business_days_between(D(2026, 1, 1) + dt.timedelta(days=i), D(2026, 1, 1) + dt.timedelta(days=i + n)) ==
      sum(1 for k in range(n) if (D(2026, 1, 1) + dt.timedelta(days=i + k)).weekday() < 5) for i in range(0, 14) for n in range(0, 40, 3)))
lines = ce.describe_diff(ce.date_diff(D(2026, 1, 1), D(2026, 12, 25)))
check("the answer reads as sentences", lines[0] == "358 days" and lines[1] == "51 weeks and 1 day" and "11 months, 24 days" in lines[2] and lines[-1].endswith("(Monday to Friday)"), lines)
check("one day is singular", ce.describe_diff(ce.date_diff(D(2026, 1, 1), D(2026, 1, 2)))[0] == "1 day")
# add
check("add days", ce.date_add(D(2026, 12, 19), days=30) == D(2027, 1, 18) and ce.date_add(D(2026, 12, 19), weeks=2) == D(2027, 1, 2))
check("subtract days", ce.date_add(D(2026, 12, 19), days=100, subtract=True) == D(2026, 9, 10))
check("a month after 31 January is the last day of February", ce.date_add(D(2026, 1, 31), months=1) == D(2026, 2, 28) and ce.date_add(D(2024, 1, 31), months=1) == D(2024, 2, 29))
check("years and months together, and back", ce.date_add(D(2026, 12, 19), years=1, months=2) == D(2028, 2, 19) and ce.date_add(D(2026, 12, 19), years=1, months=2, subtract=True) == D(2025, 10, 19))
check("a leap day plus a year", ce.date_add(D(2024, 2, 29), years=1) == D(2025, 2, 28))
check("work days skip the weekend", ce.date_add(D(2026, 12, 18), days=1, business=True) == D(2026, 12, 21) and ce.date_add(D(2026, 12, 19), days=5, business=True) == D(2026, 12, 25))
check("... backwards too", ce.date_add(D(2026, 12, 21), days=1, subtract=True, business=True) == D(2026, 12, 18))
check("weeks count 5 work days", ce.date_add(D(2026, 12, 14), weeks=2, business=True) == D(2026, 12, 28))
try: ce.date_add(D(9999, 12, 1), days=100); big = False
except ce.CalcError: big = True
check("a date too far away is explained, not a crash", big)
check("the date reads with its weekday", ce.format_date(D(2026, 12, 19)) == "Saturday 19 December 2026")
# window
from toolbox_app import launcher, killswitch as ks, news, registry
ks.check_async = lambda *a, **k: None
root = tk.Tk(); root.geometry("1100x800+0+0"); errs = []; root.report_callback_exception = lambda *a: errs.append(repr(a[1]))
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5); news.reset(); app.open_by_id("Calculator"); pump(.8)
tool = app.tool
check("the Calculator has a Dates tab with a star", [t for t, _ in tool.TABS][-1] == "dates" and news.is_new("Calculator::dates"), news.is_new("Calculator::dates"))
tool.notebook.select(3); pump(.4)
check("opening it takes the star away", not news.is_new("Calculator::dates"))
check("it opens on today, saying 0 days", "0 day" in tool.d_diff_out["text"] or "0 days" in tool.d_diff_out["text"], tool.d_diff_out["text"])
tool.d_from.set("2026-01-01"); tool.d_to.set("2026-12-25"); pump(.1)
check("typing updates the answer live", tool.d_diff_out["text"].startswith("358 days"), tool.d_diff_out["text"])
tool.d_to.set("2026-13-45"); pump(.1)
check("a bad date shows why, in red", "not a real date" in tool.d_diff_out["text"] and tool.d_diff_out["fg"] == "#c0392b")
tool.d_to.set("2026-12-25"); pump(.1)
check("... and goes back to normal", tool.d_diff_out["text"].startswith("358 days") and tool.d_diff_out["fg"] != "#c0392b")
tool.d_last.set(True); tool.dates_now(); check("count the last day", tool.d_diff_out["text"].startswith("359 days"))
tool.d_start.set("2026-12-19"); tool.d_amt["days"].set("30"); tool.d_sub.set("add"); tool.dates_now()
check("add 30 days", tool.d_add_out["text"] == "Monday 18 January 2027", tool.d_add_out["text"])
tool.d_sub.set("sub"); tool.dates_now()
check("subtract 30 days", tool.d_add_out["text"] == "Thursday 19 November 2026", tool.d_add_out["text"])
tool.d_amt["months"].set("2"); tool.d_amt["days"].set("0"); tool.d_sub.set("add"); tool.dates_now()
check("add 2 months", tool.d_add_out["text"] == "Friday 19 February 2027", tool.d_add_out["text"])
tool.d_amt["days"].set("abc"); tool.dates_now()
check("a bad number is explained", "whole number" in tool.d_add_out["text"])
tool.d_amt["days"].set("5"); tool.d_amt["months"].set("0"); tool.d_work.set(True); tool.dates_now()
check("work days only", tool.d_add_out["text"] == "Friday 25 December 2026", tool.d_add_out["text"])
tool.update(); root.update()
try:
    from PIL import ImageGrab
    ImageGrab.grab(bbox=(0, 0, 1100, 800)).save("/tmp/calc_dates.png")
except Exception as e: print("no shot", e)
tool.go_back(); pump(.2)
check("no window error", not errs, errs[:2])
check("the tab has its own entry for the menu", "dates" in registry.TAB_ENTRIES["Calculator"])
print("FAILS:", FAILS)
