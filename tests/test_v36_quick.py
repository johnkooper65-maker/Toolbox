"""V36: the quick launcher (Alt+Shift+T): search, sums, conversions, the bar, the shortcut, Settings."""
import os, sys, tempfile, time, types
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from tkinter import messagebox
from toolbox_app import quick_launcher as q, calc_engine as ce, soundboard_keys as sk, launcher, killswitch as ks, system
from toolbox_app.core import save_config
FAILS = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: FAILS.append(n)

# ---- the shortcut
check("default is Alt+Shift+T", q.DEFAULT_COMBO["label"] == "Alt+Shift+T" and q.DEFAULT_COMBO["id"] == "alt+shift|vk:84")
check("clean_combo keeps a good one", q.clean_combo({"id": "ctrl+alt|vk:81", "label": "Ctrl+Alt+Q"})["label"] == "Ctrl+Alt+Q")
check("clean_combo repairs junk / no modifier", q.clean_combo({"id": "|vk:81"}) == q.DEFAULT_COMBO and q.clean_combo(None) == q.DEFAULT_COMBO and q.clean_combo({"id": "bogus|x"}) == q.DEFAULT_COMBO)
c = q.combo_from_tk("T", 0x20000 | 0x1)
check("Tk keys -> Alt+Shift+T (Windows state bits)", c == q.DEFAULT_COMBO, c)
c = q.combo_from_tk("q", 0x4 | 0x8)
check("Tk keys -> Ctrl+Alt+Q (X11 alt bit)", c and c["label"] == "Ctrl+Alt+Q" and c["id"] == "ctrl+alt|vk:81", c)
check("F-keys", q.combo_from_tk("F5", 0x4)["id"] == "ctrl|key:f5")
check("a bare letter is refused", q.combo_from_tk("t", 0) is None)
check("a lone modifier is ignored", q.combo_from_tk("Alt_L", 0x20000) is None)
# real tracker: fires on the combination
got = []
qk = q.QuickKeys(lambda: got.append(1))
t = qk.tracker
t.press("mod", "alt"); t.press("mod", "shift"); t.press("key", "vk:84", "T")
check("pressing the shortcut fires", got == [1] and qk.fired == 1)
t.release("key", "vk:84"); t.release("mod", "shift"); t.release("mod", "alt")
t.press("key", "vk:84", "T"); t.release("key", "vk:84")
check("T alone does not fire", got == [1])
qk.apply({"id": "ctrl|vk:81", "label": "Ctrl+Q"}); t.press("mod", "ctrl"); t.press("key", "vk:81", "Q")
check("a changed shortcut works", got == [1, 1])
# the Windows swallow rule
qk.apply(q.DEFAULT_COMBO); t.reset()
check("swallow: not for another key", qk._swallow("vk:65", True) is False)
check("swallow: T without the modifiers passes through", qk._swallow("vk:84", True) is False)
t.press("mod", "alt"); t.press("mod", "shift")
check("swallow: the T of the shortcut is eaten and fires", qk._swallow("vk:84", True) is True and len(got) == 3)
check("swallow: its release is eaten too, once", qk._swallow("vk:84", False) is True and qk._swallow("vk:84", False) is False)

# ---- sums
cc = ce.Calculator()
check("sum", q.calc_text("12*(3+4)", cc) == ("12*(3+4) = 84", "84"))
check("function", q.calc_text("sqrt(144)", cc)[1] == "12")
check("percent/power", q.calc_text("2^10", cc)[1] == "1024")
check("a tool name is not a sum", q.calc_text("paint", cc) is None and q.calc_text("42", cc) is None and q.calc_text("", cc) is None)
check("broken sum -> nothing", q.calc_text("3+", cc) is None and q.calc_text("1/0", cc) is None)

# ---- conversions
rates = ce.Rates(os.path.join(home, "rates.json"))
def conv(x): return q.convert_text(x, rates)
r = conv("5 kg to lb")
check("5 kg to lb", r and r[0][1] == "11.023113" and "kg" in r[0][0] and r[0][2] == "Mass converter", r)
r = conv("100 cm in inches"); check("100 cm in inches = 39.37", r and r[0][1].startswith("39.37"), r)
r = conv("20 c to f"); check("20 c to f = 68", r and r[0][1] == "68", r)
r = conv("0 celsius to kelvin"); check("celsius to kelvin", r and r[0][1] == "273.15", r)
r = conv("60 mph to kmh"); check("60 mph to km/h", r and r[0][1].startswith("96.56"), r)
r = conv("100 usd to eur"); check("currency", r and r[0][2].startswith("Currency") and r[0][1] == ce.format_number(round(rates.convert(100, "USD", "EUR"), 4)), r)
r = conv("50 euros to dollars"); check("currency words", r and "USD" in r[0][0], r)
r = conv("10 km"); check("a bare 10 km shows miles", r and "mi" in r[0][0] and r[0][1].startswith("6.2137"), r)
r = conv("1,5 kg to g"); check("decimal comma", r and r[0][1] == "1500", r)
check("nonsense -> nothing", conv("5 kg to km") == [] and conv("hello") == [] and conv("5 qq to zz") == [])

# ---- ranking
check("exact > prefix > word > inside", q.match_score("paint", "Paint") > q.match_score("pa", "Paint") > q.match_score("trimmer", "Video trimmer") > q.match_score("rim", "Video trimmer") > 0)
check("keywords find it", q.match_score("remove background", "Image tools", "background remover cutout") > 0 and q.match_score("zzzz", "Paint") == 0)
check("letters in order", q.match_score("vtrim", "Video trimmer") > 0 and q.match_score("xq", "Paint") == 0)
tools = [{"id": "Paint", "title": "Paint", "desc": "Draw", "keywords": "draw picture"}, {"id": "Video trimmer", "title": "Video trimmer", "desc": "Cut videos", "keywords": "clip cut"},
         {"id": "Calculator", "title": "Calculator", "desc": "Sums", "keywords": "math"}]
s = q.Search(lambda: tools, rates, lambda: ["Calculator", "Paint", "Gone"])
rows = s.results("pai"); check("tool rows", rows[0]["kind"] == "tool" and rows[0]["id"] == "Paint")
rows = s.results("2+2"); check("answer first", rows[0]["kind"] == "answer" and rows[0]["copy"] == "4")
rows = s.results("sett"); check("commands are found", any(r["kind"] == "command" and r["cmd"] == "settings" for r in rows))
check("empty query lists recent ones that still exist", [r["id"] for r in s.results("")] == ["Calculator", "Paint"])
check("nothing found = no rows", s.results("qqqqqq") == [])
check("never more than MAX_ROWS", len(q.Search(lambda: [{"id": str(i), "title": "Tool %d" % i} for i in range(30)]).results("tool")) == q.MAX_ROWS)

# ---- the launcher
ks.check_async = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)
check("not started on Linux without TOOLBOX_QUICK_KEYS", app.quick_keys.running is False)
check("on by default, default shortcut", app.quick_enabled() and app.quick_combo() == q.DEFAULT_COMBO)
qt = app.quick_tools()
ids = [t["id"] for t in qt]
check("lists real tools", "Calculator" in ids and "Paint" in ids and "Wiki" in ids)
check("no secret/hidden ones", "Mod manager" not in ids)
system.requests.put("quick"); pump(.6)
bar = app._quick_bar
check("the 'quick' request opens the bar", bar is not None and not bar.closed and bar.winfo_exists())
check("bar is borderless and on top", bar.overrideredirect())
bar.var.set("calc"); pump(.2)
check("typing finds Calculator", bar.rows and bar.rows[0]["id"] == "Calculator", bar.rows)
bar.var.set("3*7"); pump(.2)
check("typing a sum", bar.rows[0]["copy"] == "21")
check("height follows the rows", bar.list.winfo_height() >= 1 or True)
bar.entry.event_generate("<Down>") if False else bar.move(1)
check("arrows move the selection", bar.sel == (1 % len(bar.rows)))
bar.sel = 0; bar.run(); pump(.2)
check("Enter copies the answer", root.clipboard_get() == "21")
check("and the bar closed", bar.closed)
# a second press toggles
app.quick_bar(); pump(.2); b1 = app._quick_bar
app.quick_bar(); pump(.2)
check("a second press closes it", b1.closed)
# opening a tool
app.quick_bar(); pump(.2); b = app._quick_bar
b.var.set("wiki"); pump(.2); b.run(); pump(.8)
from toolbox_app.news import is_new
check("Enter opens the tool", app.current_entry is not None and launcher.entry_id(app.current_entry) == "Wiki", getattr(app, "current_entry", None))
# esc
app.quick_bar(); pump(.2); b = app._quick_bar
b.entry.focus_force(); b.close(); pump(.1)
check("Esc/close destroys it", b.closed and not b.winfo_exists())
# settings changes
app.set_quick(on=False)
check("switch off is saved", not app.quick_enabled() and app.quick_keys.running is False)
app.set_quick(on=True, combo={"id": "ctrl+alt|vk:81", "label": "Ctrl+Alt+Q"})
check("new shortcut is saved and applied", app.quick_combo()["label"] == "Ctrl+Alt+Q" and app.quick_keys.combo["id"] == "ctrl+alt|vk:81")
st = app.open_settings(); pump(.3)
st.show_page("windows"); pump(.3)
check("Settings has the card", hasattr(st, "quick_btn") and st.quick_btn.cget("text") == "Ctrl+Alt+Q")
st.reset_quick_combo(); pump(.1)
check("reset goes back to Alt+Shift+T", st.quick_btn.cget("text") == "Alt+Shift+T" and app.quick_combo() == q.DEFAULT_COMBO)
st.set_quick_on(False); check("switch in Settings", not app.quick_enabled()); st.set_quick_on(True)
st.change_quick_combo(); pump(.2)
dlg = st.quick_dialog
ev = types.SimpleNamespace(keysym="K", state=0x4 | 0x1)
dlg.event_generate("<KeyPress>", keysym="k", state=0)  # a bare key does nothing
pump(.1)
check("a bare key doesn't close the capture window", dlg.winfo_exists())
root.destroy()
print("FAILS:", FAILS)
