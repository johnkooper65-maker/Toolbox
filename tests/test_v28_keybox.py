"""V28: empty API key boxes get a thick red (or yellow) outline."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import theme, keyhint, apikeys, launcher
check("red by default", theme.attention_color(theme.build_palette("light")) == theme.ALERT_RED and
      theme.attention_color(theme.build_palette("dark", "Default", None)) == theme.ALERT_RED)
print([ (n, theme.attention_color(theme.build_palette("dark", n, None))) for n in theme.SCHEMES])
red = [n for n in theme.SCHEMES if "red" in n.lower() or "rose" in n.lower() or "crimson" in n.lower()]
for n in red: check(f"yellow on the {n} scheme", theme.attention_color(theme.build_palette("dark", n, None)) == theme.ALERT_YELLOW)
check("a red accent also turns it yellow", theme.attention_color(theme.build_palette("dark", "Default", "#ff2020")) == theme.ALERT_YELLOW)
check("a blue accent stays red", theme.attention_color(theme.build_palette("dark", "Default", "#2060ff")) == theme.ALERT_RED)
check("custom red scheme", theme.attention_color(theme.build_palette("dark", "Custom", None, "#d02020")) == theme.ALERT_YELLOW)
root = tk.Tk(); root.geometry("1000x900+0+0")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
app = launcher.Launcher(root); pump(.5)
var = tk.StringVar(); e = tk.Entry(app.container, textvariable=var); e.pack(); keyhint.watch(e, var); pump(.1)
check("empty: thick red box", int(e.cget("highlightthickness")) >= 4 and e.cget("highlightbackground").lower() == theme.ALERT_RED, (e.cget("highlightthickness"), e.cget("highlightbackground")))
var.set("abc"); pump(.1)
check("typing removes it", int(e.cget("highlightthickness")) == 1 and e.cget("highlightbackground") != theme.ALERT_RED)
var.set("  "); pump(.1)
check("blank counts as empty", int(e.cget("highlightthickness")) >= 4)
app.apply_theme(); pump(.1)
check("a theme repaint keeps the box", e.cget("highlightbackground").lower() == theme.ALERT_RED)
app.set_look(scheme="Default", accent="#ff2020") if hasattr(app, "set_look") else None; pump(.2)
check("on a red look it becomes yellow", e.cget("highlightbackground").lower() == theme.ALERT_YELLOW, e.cget("highlightbackground"))
app.set_look(scheme="Default", accent="#2060ff"); pump(.2)
var.set("x"); pump(.1)
# the tools
for name, attr in (("Discord scraper", "token_entry"), ("Steam VS Keys", "key_entry"), ("18+ Scraper", "key_entry")):
    entry = app.entry_by_id(name) or [t for t in __import__("toolbox_app.registry").registry.TOOLS if t["name"] == name][0]
    if name == "18+ Scraper":
        continue
    app.open_entry(entry); pump(.6)
    ent = getattr(app.tool, attr); check(f"{name}: key box outlined while empty", int(ent.cget("highlightthickness")) >= 4)
    app.tool.go_back(); pump(.2)
# first-start window: required keys get it, optional ones don't
frame, rows = apikeys.build_rows(app.container, attention=True)
frame.pack(); pump(.2)
check("required key row has the box", int(rows["ggdeals"].entry.cget("highlightthickness")) >= 4)
check("optional key row does not", int(rows["virustotal"].entry.cget("highlightthickness")) == 1)
frame2, rows2 = apikeys.build_rows(app.container); frame2.pack(); pump(.1)
check("the Settings list stays calm", int(rows2["ggdeals"].entry.cget("highlightthickness")) == 1)
rows["ggdeals"].var.set("abc"); pump(.1)
check("filled in: box gone", int(rows["ggdeals"].entry.cget("highlightthickness")) == 1)
root.destroy()
print("ALL OK" if not fails else f"FAILS: {fails}")
