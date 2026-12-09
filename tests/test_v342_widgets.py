"""34.2: the new menu widgets: calendar, Steam game, battery and power plan, dice and coin, downloads, countdowns, quote / fact."""
import os, sys, tempfile, time, json, random
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox")); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from datetime import date, datetime, timedelta
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, filedialog
from toolbox_app import launcher, killswitch as ks, menuwidgets as mw, menulayout as ml, widgets_extra as wx
from toolbox_app.core import save_config, load_config
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
T = Path(tempfile.mkdtemp())

# ---------------- calendar
g = wx.month_grid(2026, 12, {3, 25}, date(2026, 12, 4))
flat = [d for w in g for d in w]
check("calendar: 31 days, Monday first", sum(1 for d in flat if d[0]) == 31 and g[0][1][0] == 1 and len(g[0]) == 7, g[0])
check("calendar: marked days and today", (3, True, False) in flat and (4, False, True) in flat and (25, True, False) in flat)
check("calendar: month names and shifting", wx.month_title(2026, 12) == "December 2026" and wx.shift_month(2026, 12, 1) == (2027, 1) and wx.shift_month(2026, 1, -1) == (2025, 12))

# ---------------- countdowns
check("dates are understood", wx.parse_day("2027-03-14") == date(2027, 3, 14) and wx.parse_day("14-03-2027") == date(2027, 3, 14) and wx.parse_day("14/3/2027") == date(2027, 3, 14) and wx.parse_day("nope") is None)
check("add: bad input refused", wx.add_countdown("", "2027-01-01") is None and wx.add_countdown("x", "soon") is None)
wx.add_countdown("GTA 6", "2027-05-26"); wx.add_countdown("Mum", "1970-12-20", yearly=True); wx.add_countdown("Past", "2020-01-01")
check("three saved", len(wx.countdowns()) == 3)
today = date(2026, 12, 4)
rows = wx.countdown_rows(today)
check("soonest first, past ones last", [r[0].split("   ")[0] for r in rows] == ["Mum", "GTA 6", "Past"], rows)
check("yearly goes to the next turn", wx.days_left({"name": "Mum", "date": "1970-12-20", "yearly": True}, today) == 16 and wx.days_left({"name": "x", "date": "1970-12-01", "yearly": True}, today) == 362)
check("words", wx.countdown_text(0) == "today!" and wx.countdown_text(1) == "tomorrow" and wx.countdown_text(5) == "5 days" and wx.countdown_text(-3) == "3 days ago")
check("29 February repeats", wx.days_left({"name": "x", "date": "2024-02-29", "yearly": True}, date(2026, 2, 1)) == 28)
check("days in a month for the calendar", 20 in wx.countdown_days_in_month(2026, 12, today))
check("remove", wx.remove_countdown(2) and len(wx.countdowns()) == 2 and not wx.remove_countdown(9))

# ---------------- steam
ses = wx.SteamSession(clock=iter([100.0, 160.0, 400.0, 500.0]).__next__)
check("steam: no game", ses.update(0) == (0, 0.0))
check("steam: a game starts", ses.update(730) == (730, 0.0))
a, secs = ses.update(730)
check("steam: time in the game", a == 730 and secs == 240.0, secs)
steam = T / "Steam"; (steam / "steamapps").mkdir(parents=True); lib2 = T / "Lib2"; (lib2 / "steamapps").mkdir(parents=True)
(steam / "steamapps" / "libraryfolders.vdf").write_text('"libraryfolders"\n{\n "0" { "path" "%s" }\n "1" { "path" "%s" }\n}' % (str(steam).replace("\\", "\\\\"), str(lib2).replace("\\", "\\\\")))
(lib2 / "steamapps" / "appmanifest_730.acf").write_text('"AppState"\n{\n\t"appid"\t"730"\n\t"name"\t\t"Counter-Strike 2"\n}')
check("steam: the name from a second library folder", wx.app_name(730, str(steam)) == "Counter-Strike 2" and wx.app_name(5, str(steam)) == "Game 5")
reg = {"RunningAppID": 730, "SteamPath": str(steam)}
rd = lambda path, name: reg.get(name)
wx.STEAM = wx.SteamSession(); r = wx.steam_now(wx.STEAM, rd)
check("steam_now: playing", r["playing"] and r["name"] == "Counter-Strike 2" and r["appid"] == 730, r)
reg["RunningAppID"] = 0
r = wx.steam_now(wx.STEAM, rd)
check("steam_now: left the game -> the last game is remembered", not r["playing"] and "Counter-Strike 2" in r["last"], r)
check("duration words", wx.duration_text(75) == "1 min" and wx.duration_text(3700) == "1 h 01 min" and wx.duration_text(20) == "20 s")

# ---------------- battery
check("power status: no battery", wx.parse_power_status(1, 128, 255, 0xFFFFFFFF) == {"has_battery": False, "percent": None, "plugged": True, "charging": False, "seconds_left": None})
st = wx.parse_power_status(0, 0, 80, 7260)
check("power status: on battery", st["has_battery"] and st["percent"] == 80 and not st["plugged"] and st["seconds_left"] == 7260, st)
check("power status: charging", wx.parse_power_status(1, 8, 55, 0xFFFFFFFF)["charging"])
text = "Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e  (Balanced) *\nPower Scheme GUID: 8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c  (High performance)\nPower Scheme GUID: a1841308-3541-4fab-bc81-f71556f20b4a  (Power saver)"
plans = wx.parse_plans(text)
check("plans parsed", [p[1] for p in plans] == ["Balanced", "High performance", "Power saver"] and plans[0][2] and not plans[1][2])
check("next plan cycles", wx.next_plan(plans)[1] == "High performance" and wx.next_plan([(p[0], p[1], p[1] == "Power saver") for p in plans])[1] == "Balanced" and wx.next_plan(plans[:1]) is None)
ran = []
check("set plan: only a real guid", wx.set_plan(plans[1][0], runner=lambda a: ran.append(a) or "") and ran == [("/setactive", plans[1][0])] and not wx.set_plan("x; calc", runner=lambda a: ran.append(a) or ""))
big, rows = wx.power_rows({"battery": st, "plans": plans})
check("power rows", big == "80%" and rows[0].startswith("On battery, 2 h 01 min left") and rows[1] == "Plan: Balanced", (big, rows))
check("power rows, desktop", wx.power_rows({"battery": {"has_battery": False, "plugged": True}, "plans": []})[0] == "No battery")
pc = wx.PowerCache(battery=lambda: st, plans=lambda: plans); pc.want(wait=True)
check("power cache fills in", pc.data["battery"] == st and pc.data["plans"] == plans)

# ---------------- downloads
d = T / "dl"; d.mkdir()
now = time.time()
for i, name in enumerate(["a.zip", "b.png", "c.exe", "d.txt", "e.mp4", "f.pdf", "g.crdownload", ".hidden", "desktop.ini"]):
    p = d / name; p.write_text("x" * (i + 1)); os.utime(p, (now - 1000 + i * 10, now - 1000 + i * 10))
(d / "sub").mkdir()
got = wx.latest_files(str(d), 5)
check("downloads: newest 5, no folders / partial / hidden", [os.path.basename(p) for p, _m, _s in got] == ["f.pdf", "e.mp4", "d.txt", "c.exe", "b.png"], got)
check("downloads: missing folder", wx.latest_files(str(T / "nope")) == [])
check("age and size words", wx.age_text(now - 30, now) == "just now" and wx.age_text(now - 300, now) == "5 min ago" and wx.age_text(now - 7200, now) == "2 h ago" and wx.age_text(now - 200000, now) == "2 d ago" and wx.size_text(500) == "500 B" and wx.size_text(1536) == "1.5 KB")
save_config({"downloads_widget_folder": str(d)})
check("the chosen folder is used", wx.downloads_folder() == str(d))

# ---------------- quote / fact
check("quote parsed", wx.parse_quote('[{"q":"Hi there","a":"Me","h":"x"}]') == ("Hi there", "Me") and wx.parse_quote("garbage") is None and wx.parse_quote("[]") is None)
check("fact parsed", wx.parse_fact('{"id":"1","text":"Bananas are berries."}') == "Bananas are berries." and wx.parse_fact("{}") is None)
calls = []
def fake_fetch(url):
    calls.append(url)
    return '[{"q":"Live quote","a":"Someone"}]' if "zenquotes" in url else '{"text":"Live fact"}'
dt = wx.DailyText(fetch=fake_fetch, today=lambda: date(2026, 12, 4), path=str(T / "q.json"))
t0, a0, live0 = dt.get("quote", wait=True)
check("quote: read from the site, kept for the day", (t0, a0, live0) == ("Live quote", "Someone", True) and len(calls) == 1)
dt.get("quote", wait=True)
check("... and not read again the same day", len(calls) == 1)
check("fact works too", dt.get("fact", wait=True)[:1] == ("Live fact",))
dt2 = wx.DailyText(fetch=lambda u: (_ for _ in ()).throw(OSError("offline")), today=lambda: date(2026, 12, 4), path=str(T / "q2.json"))
t1, a1, live1 = dt2.get("quote", wait=True)
check("offline: a stored line, the same all day", not live1 and t1 and (t1, a1) == wx.fallback("quote", date(2026, 12, 4)))
check("a new day reads again", dt.today() and wx.DailyText(fetch=fake_fetch, today=lambda: date(2026, 12, 5), path=str(T / "q.json")).get("quote", wait=True)[2])
check("words wrap", all(len(l) <= 20 for l in wx.wrap_words("the quick brown fox jumps over the lazy dog again and again", 20)))

# ---------------- dice
r = wx.Rolls(random.Random(1))
v = r.roll(20)
check("dice: a d20 gives 1-20", 1 <= v <= 20 and r.big == str(v) and r.rows[0] == "d20")
check("dice: a bad die is a d6", 1 <= r.roll(7) <= 6)
side = r.flip()
check("coin", side in ("Heads", "Tails") and r.big == side and r.rows[0] == "coin" and r.rows[1].startswith("Before:"))

# ---------------- in the menu
messagebox.showinfo = lambda *a, **k: None; messagebox.showerror = lambda *a, **k: None
root = tk.Tk(); root.geometry("1300x950+0+0")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
app = launcher.Launcher(root); pump(.8)
kinds = ("calendar", "steamnow", "battery", "dice", "downloads", "countdown", "quote")
check("the Add widgets list knows the new kinds", all(k in ml.WIDGET_KINDS for k in kinds))
for k in kinds:
    app.add_widget(k)
pump(1.0)
gw = app.grid_widget
ws = [e for e in gw.tools if e.get("widget") in kinds]
check("all seven new widgets are on the menu", len(ws) == 7, len(ws))
check("... and drawn", len(gw._wmeta) >= 7, len(gw._wmeta))
for e in ws:
    c = app.widget_content(e)
    check("content: " + e["widget"], isinstance(c, dict) and c["title"])
cal_e = next(e for e in ws if e["widget"] == "calendar")
cc = app.widget_content(cal_e)
check("calendar content has the month", cc["calendar"]["title"] == datetime.now().strftime("%B %Y") and len(cc["calendar"]["weeks"]) >= 4)
app.widget_act(cal_e, "cal_next"); y, m = wx.shift_month(datetime.now().year, datetime.now().month, 1)
check("calendar next month", app.widget_content(cal_e)["calendar"]["title"] == wx.month_title(y, m))
app.widget_act(cal_e, "cal_today"); check("calendar back to today", app.widget_content(cal_e)["calendar"]["title"] == datetime.now().strftime("%B %Y"))
dice_e = next(e for e in ws if e["widget"] == "dice")
app.widget_act(dice_e, "roll20"); check("dice button rolls", app.widget_content(dice_e)["rows"][0] == "d20")
app.widget_act(dice_e, "flip"); check("coin button flips", app.widget_content(dice_e)["big"] in ("Heads", "Tails"))
q_e = next(e for e in ws if e["widget"] == "quote")
check("quote widget shows text", len(app.widget_content(q_e)["rows"]) >= 1)
app.widget_act(q_e, "quote_swap"); check("quote swaps to a fact", app.widget_content(q_e)["title"] == "Fact of the day")
dl_e = next(e for e in ws if e["widget"] == "downloads")
dc = app.widget_content(dl_e)
check("downloads content lists files", [os.path.basename(p) for p, _l, _s in dc["files"]][0] == "f.pdf", dc["files"])
opened = []
mw._open_path = lambda p: opened.append(p) or True
app.widget_act(dl_e, "file:" + str(d / "f.pdf")); check("clicking a download opens it", opened == [str(d / "f.pdf")])
# a click on a row of the widget in the canvas = open; a drag = drag_out
dragged = []
app.drag_out = lambda paths: dragged.append(paths) or True
gw.update_idletasks(); pump(.4)
idx = next(i for i, e in enumerate(gw.tools) if e.get("widget") == "downloads")
regs = [r for r in gw._wregions.get(idx, []) if r[4].startswith("file:")]
check("download rows are clickable regions", len(regs) == 5, len(regs))
x1, y1, x2, y2, act = regs[0]
class Ev: pass
def ev(x, y):
    e = Ev(); e.x = int(x - gw.canvas.canvasx(0)); e.y = int(y - gw.canvas.canvasy(0)); e.state = 0; e.x_root = e.y_root = 0; return e
gw._widget_click(idx, ev((x1 + x2) / 2, (y1 + y2) / 2))
gw._drag_release(ev((x1 + x2) / 2, (y1 + y2) / 2))
check("press and release on a row: opens the file", opened[-1] == act[5:], opened)
gw._widget_click(idx, ev((x1 + x2) / 2, (y1 + y2) / 2))
gw._drag_motion(ev((x1 + x2) / 2 + 30, (y1 + y2) / 2))
check("press and drag: takes the file out", dragged == [[act[5:]]], dragged)
gw._drag_release(ev((x1 + x2) / 2 + 30, (y1 + y2) / 2))
check("... and the release afterwards opens nothing", len(opened) == 2, opened)
# the countdown window
from toolbox_app.countdown_ui import CountdownWindow
cw = CountdownWindow(app); cw.name.insert(0, "Zelda"); cw.day.insert(0, "2027-03-03")
check("countdown window adds", cw.add() and any(e["name"] == "Zelda" for e in wx.countdowns()))
cw.name.insert(0, "x"); cw.day.insert(0, "no")
check("countdown window refuses a bad date", not cw.add() and cw.msg.cget("text"))
cw.lb.selection_set(0); check("countdown window removes", cw.remove()); cw.win.destroy()
# drag-out fallback: clipboard when no virtual drag
from toolbox_app import virtualdrag, fileclip
app2 = launcher.Launcher.__new__(launcher.Launcher)
del app.drag_out
copied = []
fileclip.copy_files = lambda paths, hwnd=0: copied.append(paths) or True
check("drag_out falls back to the clipboard off Windows", launcher.Launcher.drag_out(app, [str(d / "f.pdf")]) and copied == [[str(d / "f.pdf")]], copied)
check("drag_out ignores a missing file", launcher.Launcher.drag_out(app, [str(d / "nope")]) is False)
# remove them again
for e in list(ws):
    app.remove_widget(e["wid"])
pump(.4)
check("removed", not any(e.get("widget") in kinds for e in app.menu_entries()))
print("FAILS", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
