import os, sys, tempfile, time, json
from datetime import date, datetime
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks, menulayout as ml, menupanels, themes, theme, settings, snow as snowmod
from toolbox_app.core import save_config, load_config
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
# ================= themes.py (no windows)
look = themes.export_look("Mine", "dark", "Ocean", "#ff0000", "")
p = os.path.join(home, "a.toolboxtheme"); themes.save_look(p, look)
check("a theme file round-trips", themes.read_look(p) == {"name": "Mine", "mode": "dark", "scheme": "Ocean", "accent": "#ff0000", "scheme_color": ""})
def bad(data):
    try: themes.clean_look(data); return False
    except ValueError: return True
check("wrong kind / mode / scheme refused", bad({"kind": "x"}) and bad({"kind": themes.FILE_KIND, "mode": "blue", "scheme": "Ocean"}) and bad({"kind": themes.FILE_KIND, "mode": "dark", "scheme": "Nope"}) and bad({"kind": themes.FILE_KIND, "mode": "dark", "scheme": "Custom", "scheme_color": "red"}))
open(os.path.join(home, "junk.toolboxtheme"), "w").write("not json")
try: themes.read_look(os.path.join(home, "junk.toolboxtheme")); check("junk file refused", False)
except ValueError: check("junk file refused", True)
c = themes.clean_look({"kind": themes.FILE_KIND, "mode": "light", "scheme": "Default", "accent": "zzz", "scheme_color": "nope", "name": "  x  y "})
check("bad accent dropped, name tidied", c["accent"] == "" and c["name"] == "x y" and c["scheme_color"] == "")
check("parse_clock", themes.parse_clock("7:30", "07:00") == 450 and themes.parse_clock("25:00", "07:00") == 420 and themes.parse_clock("junk", "19:00") == 1140)
d = lambda h, m=0: datetime(2026, 12, 3, h, m)
check("mode by time", themes.mode_by_time(d(12)) == "light" and themes.mode_by_time(d(6, 59)) == "dark" and themes.mode_by_time(d(7)) == "light" and themes.mode_by_time(d(19)) == "dark" and themes.mode_by_time(d(23)) == "dark")
check("mode by time across midnight", themes.mode_by_time(d(23), "20:00", "06:00") == "light" and themes.mode_by_time(d(12), "20:00", "06:00") == "dark")
check("auto_mode picks the source", themes.auto_mode("time", d(12)) == "light" and themes.auto_mode("windows", windows=lambda: "dark") == "dark" and themes.auto_mode("off") is None and themes.auto_mode("windows", windows=lambda: None) is None)
check("seasons", themes.season_of(date(2026, 12, 1)) == "winter" and themes.season_of(date(2026, 4, 1)) == "spring" and themes.season_of(date(2026, 7, 9)) == "summer" and themes.season_of(date(2026, 10, 9)) == "autumn")
check("southern hemisphere flips", themes.season_of(date(2026, 12, 1), southern=True) == "summer")
check("scheme for day uses defaults, saved choices and the switch", themes.scheme_for_day(False, {}, date(2026, 12, 1)) is None and themes.scheme_for_day(True, {}, date(2026, 12, 1)) == "Ocean" and themes.scheme_for_day(True, {"winter": "Berry", "summer": "bogus"}, date(2026, 12, 1)) == "Berry" and themes.scheme_for_day(True, {"summer": "bogus"}, date(2026, 7, 1)) == "Sunset")
check("snow modes", themes.snow_active("december", date(2026, 12, 3)) and not themes.snow_active("december", date(2026, 6, 3)) and themes.snow_active("always", date(2026, 6, 3)) and not themes.snow_active("off", date(2026, 12, 3)))
check("every scheme in the season defaults exists", all(v in theme.SCHEMES for v in themes.DEFAULT_SEASON_SCHEMES.values()))
# ================= launcher
ks.check_async = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None; messagebox.showerror = lambda *a, **k: None; messagebox.askyesno = lambda *a, **k: True
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.8)
popped = []
launcher.popup = menupanels.popup = lambda m, x, y: popped.append(m)
def labels(m):
    out = []
    for i in range(m.index("end") + 1 if m.index("end") is not None else 0):
        try: out.append(m.entrycget(i, "label"))
        except tk.TclError: out.append(None)
    return out
def key(e): return launcher.entry_id(e)
def g(): return app.grid_widget
# ---- widget sizes
check("clock widget default 2x1", ml.widget_size("clock") == (2, 1))
app.add_widget("clock"); pump(.3)
wid = ml.widgets(app.custom)[0]["id"]
we = next(e for e in app.menu_entries() if e.get("widget") == "clock")
popped.clear(); app._widget_context(we, 5, 5)
check("widget menu has a Size submenu", "Size" in labels(popped[-1]), labels(popped[-1]))
check("invalid sizes refused", not app.set_widget_size(wid, 9, 9) and not app.set_widget_size(wid, 0, 1) and not app.set_widget_size("nope", 2, 2))
check("resize to Large", app.set_widget_size(wid, 4, 2)); pump(.4)
wi = next(i for i, e in enumerate(g().tools) if e.get("widget") == "clock")
check("grid draws it 4 wide and 2 high", g()._cells[wi][2:] == (4, 2), g()._cells[wi])
check("the size is saved", ml.widgets(app.custom)[0].get("size") == [4, 2] and load_config()["menu"]["widgets"][0]["size"] == [4, 2])
check("entry carries the size", next(e for e in app.menu_entries() if e.get("widget") == "clock").get("size") == [4, 2])
popped.clear(); app._widget_context(next(e for e in app.menu_entries() if e.get("widget") == "clock"), 5, 5)
size_menu = [w for w in popped[-1].winfo_children()] if popped else []
app.set_widget_size(wid, 2, 1); pump(.3)
check("the normal size is not stored", "size" not in ml.widgets(app.custom)[0])
wi = next(i for i, e in enumerate(g().tools) if e.get("widget") == "clock")
check("back to 2x1", g()._cells[wi][2:] == (2, 1))
check("narrow grids still clamp", ml.widget_size("clock", 2, (6, 3)) == (2, 3))
# ---- folders
tools = app.visible_tools()
ka, kb, kc, kd, ke, kf = [key(t) for t in tools[:6]]
app.android_drop(kb, ("merge", kc)); pump(.4)
fid = ml.folders(app.custom)[0]["id"]
fe = next(e for e in app.menu_entries() if e.get("folder") == fid)
check("a folder has the standard colour", fe["colors"] == ml.DEFAULT_FOLDER_COLORS)
popped.clear(); app._folder_context(fe, 5, 5)
check("folder menu has Colour", "Colour" in labels(popped[-1]), labels(popped[-1]))
check("unknown folder refused", app.set_folder_color("nope", "Blue") is False)
check("set a colour", app.set_folder_color(fid, "Blue")); pump(.3)
fe2 = next(e for e in app.menu_entries() if e.get("folder") == fid)
check("the tile's colours change", fe2["colors"] == ml.FOLDER_COLORS["Blue"], fe2["colors"])
check("the colour is saved", load_config()["menu"]["folders"][0]["color"] == "Blue")
im1 = app.tool_icon(fe, 84); im2 = app.tool_icon(fe2, 84)
check("a differently coloured folder gets its own picture", im1 is not im2)
app.set_folder_color(fid, "Nonsense")
check("anything else puts the standard colour back", ml.folder_by_id(app.custom, fid)["color"] == "")
# 3x3 preview
for k in (kd, ke, kf):
    app.android_drop(k, ("merge", ml.FOLDER + fid))
pump(.3)
kids = [(e, None) for e in app.folder_children(fid)]
from toolbox_app import menu as menumod
check("the folder holds five tools", len(kids) == 5, len(kids))
img = menumod.render_folder_icon(kids, 84, ml.folder_colors(""))
check("a folder with more than four tools renders a 3x3 preview", img.size == (84, 84))
img4 = menumod.render_folder_icon(kids[:4], 84, ml.folder_colors(""))
check("and a small one still renders", img4.size == (84, 84) and img.tobytes() != img4.tobytes())
# ---- drag out of an opened folder
fe = next(e for e in app.menu_entries() if e.get("folder") == fid)
app.open_entry(fe); pump(.6)
fw = next(w for w in app._panels if isinstance(w, menupanels.FolderWindow))
check("the folder grid knows how to hand tools out", fw.grid_view.host.drop_out == fw.drop_out)
gv = fw.grid_view
class Ev: pass
ev = Ev(); ev.x, ev.y = -40, 50
check("a point beyond the edge is outside", gv._outside(ev) is True)
ev2 = Ev(); ev2.x, ev2.y = 10, 10
check("a point inside is not", gv._outside(ev2) is False)
moving_key = key(gv.tools[0])
gv._drag = {"i": 0, "lo": 0, "hi": len(gv.tools) - 1, "moving": [0], "slot": 0, "moved": True, "ox": 0, "oy": 0, "x0": 0, "y0": 0,
            "wx": 0, "wy": 0, "goal": {}, "last": 0, "wig": 0, "wig_due": 0, "frames": None}
gv._drag_release(ev); pump(.4)
check("dropping outside takes the tool out of the folder", moving_key not in ml.folder_by_id(app.custom, fid)["keys"], ml.folder_by_id(app.custom, fid)["keys"])
check("it is back on the menu", moving_key in [key(e) for e in app.menu_entries()])
check("the folder window now shows four", len(fw.entries()) == 4 and len(fw.grid_view.tools) == 4)
# a drop inside only reorders
before = list(ml.folder_by_id(app.custom, fid)["keys"])
gv._drag = {"i": 0, "lo": 0, "hi": len(gv.tools) - 1, "moving": [0], "slot": 0, "moved": True, "ox": 0, "oy": 0, "x0": 0, "y0": 0,
            "wx": 0, "wy": 0, "goal": {}, "last": 0, "wig": 0, "wig_due": 0, "frames": None}
gv._drag_release(ev2); pump(.3)
check("dropping inside keeps everything in the folder", sorted(ml.folder_by_id(app.custom, fid)["keys"]) == sorted(before))
# the main menu has no drop_out
check("the main menu grid has no drop_out", getattr(g().host, "drop_out", None) is None)
fw.close(animate=False); pump(.2)
# ---- snow
app.set_look_setting(snow="always"); pump(.5)
check("snow falls when it is on", len(g().snow.flakes) > 10 and len(g().canvas.find_withtag("snow")) == len(g().snow.flakes))
y0 = [f[2] for f in g().snow.flakes][:5]; pump(.5)
check("the flakes move", [f[2] for f in g().snow.flakes][:5] != y0)
order = list(g().canvas.find_all()); tiles_top = g().canvas.find_withtag("tile0")
check("flakes sit behind the tiles", tiles_top and max(order.index(i) for i in g().canvas.find_withtag("snow")) < order.index(tiles_top[0]))
theme.REDUCE_MOTION = True; pump(.5)
check("reduce motion stops it", g().snow.flakes == [] and not g().canvas.find_withtag("snow"))
theme.REDUCE_MOTION = False
app.set_look_setting(snow="off"); pump(.3)
check("snow off", not g().canvas.find_withtag("snow") and load_config()["snow"] == "off")
app.set_look_setting(snow="bogus"); check("a bogus value is ignored", app.look_settings()["snow"] == "off")
app.set_look_setting(snow="december"); pump(.3)
check("december mode follows the date", bool(g().canvas.find_withtag("snow")) == (date.today().month == 12))
# ---- automatic look
app.set_look(mode="dark", scheme="Default"); app.set_look_setting(auto_mode="off", season_themes=False)
_orig_auto = app.auto_look
app.auto_look = lambda now=None, **kw: _orig_auto(now or datetime(2026, 12, 3, 22, 0), **kw)     # (the real clock must not decide: the loop calls it every second)
check("nothing automatic by default", app.auto_look() is False)
app.set_look_setting(auto_mode="time")
app.set_look(mode="dark", save=False)               # (the automatic switch on the line above already followed the real clock)
check("the clock switches to light at noon", app.auto_look(datetime(2026, 12, 3, 12)) is True and app.mode == "light")
check("nothing saved by the automatic change", load_config()["theme"] == "dark")
check("same again does nothing", app.auto_look(datetime(2026, 12, 3, 13)) is False)
check("and dark at night", app.auto_look(datetime(2026, 12, 3, 22)) is True and app.mode == "dark")
app.set_look_setting(auto_light_from="08:30", auto_dark_from="18:15")
check("times are saved", app.look_settings()["auto_light_from"] == "08:30")
check("custom times are used", app.auto_look(datetime(2026, 12, 3, 8, 0)) is False and app.mode == "dark" and app.auto_look(datetime(2026, 12, 3, 9, 0)) is True and app.mode == "light")
app.set_look_setting(auto_mode="off"); pump(.2)
check("switching it off puts the saved look back", app.mode == "dark")
app.set_look_setting(season_themes=True, season_schemes={"winter": "Berry"}); pump(.2)
check("the season's scheme is applied", app.auto_look(datetime(2026, 12, 3, 12)) is False and app.scheme == "Berry", app.scheme)
check("another season, another scheme", app.auto_look(datetime(2026, 7, 3, 12)) is True and app.scheme == "Sunset")
check("the saved scheme is still the person's own", load_config()["scheme"] == "Default")
app.set_look_setting(season_themes=False); pump(.2)
check("seasons off restores the saved scheme", app.scheme == "Default")
# ---- export / import
app.set_look(mode="light", scheme="Forest", accent="#7c3aed")
pth = os.path.join(home, "mine.toolboxtheme")
app.export_theme(pth, "Forest day")
data = json.load(open(pth))
check("export writes the look", data["kind"] == themes.FILE_KIND and data["scheme"] == "Forest" and data["accent"] == "#7c3aed" and data["mode"] == "light" and data["name"] == "Forest day")
app.set_look(mode="dark", scheme="Default", accent="")
res = app.import_theme(pth); pump(.2)
check("import applies it and saves it", app.mode == "light" and app.scheme == "Forest" and app.accent == "#7c3aed" and load_config()["scheme"] == "Forest" and res["name"] == "Forest day")
try: app.import_theme(os.path.join(home, "junk.toolboxtheme")); check("a bad file is refused and changes nothing", False)
except ValueError: check("a bad file is refused and changes nothing", app.scheme == "Forest")
# ---- settings
app.open_settings(); pump(.5); sw = app._settings
sw.show_page("appearance"); pump(.3)
check("settings has the new cards", all(hasattr(sw, n) for n in ("auto_var", "snow_var", "theme_msg")))
check("the season card is gone from Settings", not hasattr(sw, "season_vars") and not hasattr(sw, "season_sw"))
def _texts(w):
    out = []
    for c in w.winfo_children():
        try: out.append(str(c.cget("text")))
        except Exception: pass
        out += _texts(c)
    return out
page_texts = _texts(sw.pages["appearance"][1])
check("no season text on the Appearance page", not any("season" in t.lower() for t in page_texts))
def _ancestors(w):
    out = []
    while w is not None:
        out.append(w); w = w.master
    return out
shared = [a for a in _ancestors(sw.snow_box) if a in _ancestors(sw.dark)]
check("snow is in the same card as Dark mode (Theme)", len(shared) > 0 and shared[0] is not sw.pages["appearance"][1] and shared[0].winfo_class() == "Frame" and shared[0].winfo_children().__len__() >= 2, shared[:1])
sw.auto_var.set("By the time of day"); sw._b = None
from tkinter import ttk
box = [w for w in sw.pages["appearance"][1].winfo_children()]
settings.SettingsWindow.ask_save_theme = staticmethod(lambda parent, name: os.path.join(home, "from_settings.toolboxtheme"))
check("export from Settings", sw.export_theme() and os.path.isfile(os.path.join(home, "from_settings.toolboxtheme")) and "Saved" in sw.theme_msg.cget("text"))
app.set_look(mode="dark", scheme="Default", accent="")
settings.SettingsWindow.ask_open_theme = staticmethod(lambda parent: os.path.join(home, "from_settings.toolboxtheme"))
r = sw.import_theme(); pump(.2)
check("import from Settings applies it and moves the dark switch", r is not None and app.mode == "light" and sw.dark.on is False and "Now using" in sw.theme_msg.cget("text"), sw.theme_msg.cget("text"))
settings.SettingsWindow.ask_open_theme = staticmethod(lambda parent: os.path.join(home, "junk.toolboxtheme"))
check("a bad file shows the reason", sw.import_theme() is None and "could not be read" in sw.theme_msg.cget("text"))
sw.light_from.set("9:5"); sw.dark_from.set("22:00"); sw.save_auto_times()
check("times are tidied and saved", sw.light_from.get() == "07:00" and load_config()["auto_dark_from"] == "22:00", (sw.light_from.get(), load_config().get("auto_dark_from")))
sw.light_from.set("6:45"); sw.save_auto_times()
check("a good time is kept", sw.light_from.get() == "06:45" and load_config()["auto_light_from"] == "06:45")
sw.snow_var.set("Always"); sw.snow_box.event_generate("<<ComboboxSelected>>"); pump(.2)
check("the snow choice in the Theme card still works", load_config().get("snow") == "always" or app.look_settings()["snow"] == "always", app.look_settings()["snow"])
print("FAILS", fails) if fails else print("ALL OK")
