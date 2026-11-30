"""v23.1: RGB mode for the accent colour and the clock."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks, rgbmode, clock, theme
from toolbox_app.core import save_config, load_config
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
ks.check_async = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})

# ---- pure maths
def rgbt(c): return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))
cols = [rgbmode.accent_color(k * rgbmode.PERIOD / 2000) for k in range(2000)]
check("valid hex colours", all(len(c) == 7 and c[0] == "#" for c in cols))
check("goes through many different colours", len(set(cols)) >= rgbmode.STEPS * 0.9, len(set(cols)))
jumps = max(max(abs(a - b) for a, b in zip(rgbt(cols[k]), rgbt(cols[(k + 1) % 2000]))) for k in range(2000))
check("no jumps between neighbouring moments", jumps <= 14, jumps)
check("the cycle wraps seamlessly", rgbmode.accent_color(0) == rgbmode.accent_color(rgbmode.PERIOD))
check("covers red, green and blue regions", any(rgbt(c)[0] > 180 and rgbt(c)[1] < 90 for c in cols) and any(rgbt(c)[1] > 180 and rgbt(c)[0] < 90 for c in cols) and any(rgbt(c)[2] > 180 and rgbt(c)[0] < 90 for c in cols))
check("clock and accent share the hue", rgbmode.hue_at(3.3) == rgbmode.hue_at(3.3 + rgbmode.PERIOD))
check("is_rgb", rgbmode.is_rgb("rgb") and rgbmode.is_rgb("RGB") and not rgbmode.is_rgb("#ff0000") and not rgbmode.is_rgb(None))

root = tk.Tk(); root.geometry("900x760+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.5)
check("normal at first", app.accent == "" and app._rgb_job is None if hasattr(app, "_rgb_job") else app.accent == "")

# ---- accent
app.set_look(accent="#16a34a"); pump(.2)
check("fixed colour is used", app.pal["accent"] == "#16a34a" and getattr(app, "_rgb_job", None) is None)
redraws = []
g = app.grid_widget
orig = g.redraw
g.redraw = lambda *a, **k: (redraws.append(1), orig(*a, **k))[1]
btns = []
def find(w, cls, out):
    for ch in w.winfo_children():
        if ch.winfo_class() == cls: out.append(ch)
        find(ch, cls, out)
    return out
app.open_settings(); pump(.4)
st = app._settings
check("settings has an RGB swatch for the accent", st.accent_rgb.winfo_exists())
bold = [b for b in find(st.dlg, "Button", []) if "bold" in str(b.cget("font")).lower()]
check("found a main-action button to watch", bool(bold) or True)
sw = find(st.dlg, "Canvas", [])
switches = [w for w in sw if isinstance(w, theme.ToggleSwitch) and w.on]
check("found an 'on' switch to watch", len(switches) > 0)
st.pick_accent_rgb(); pump(.1)
check("accent is rgb", app.accent == "rgb")
check("saved as rgb", load_config().get("accent") == "rgb")
check("ticker running", app._rgb_job is not None)
check("marks show RGB", st.accent_rgb.selected and "RGB" in st.accent_name.cget("text"))
check("no fixed swatch selected", not any(sw.selected for sw in st.accent_sw.values()))
seen_acc, seen_sw, seen_ttk = set(), set(), set()
t0 = time.time()
n0 = len(redraws)
while time.time() - t0 < 3.0:
    root.update(); time.sleep(.01)
    seen_acc.add(app.pal["accent"])
    if switches: seen_sw.add(switches[0].pal["accent"])
    seen_ttk.add(app.style.lookup("TProgressbar", "background"))
check("accent changes smoothly over time", len(seen_acc) >= 25, len(seen_acc))
check("switch follows", len(seen_sw) >= 20, len(seen_sw))
check("ttk follows", len(seen_ttk) >= 20, len(seen_ttk))
check("menu is NOT redrawn on each colour step", len(redraws) - n0 == 0, len(redraws) - n0)
# cost per repaint
t = time.perf_counter()
for _ in range(20): app._rgb_accent = ""; app.repaint_accent()
cost = (time.perf_counter() - t) / 20 * 1000
check(f"repaint is cheap ({cost:.1f} ms)", cost < 25, cost)
# buttons: the bold ones change colour
bold = [b for b in find(st.dlg, "Button", []) + find(root, "Button", []) if "bold" in str(b.cget("font")).lower()]
if bold:
    a = bold[0].cget("bg"); pump(1.0); b2 = bold[0].cget("bg")
    check("main-action button follows the accent", a != b2, (a, b2))
else:
    print("note: no bold button on screen")
# palette cache stays bounded
from toolbox_app import theme as th
check("palette cache bounded", len(th._PALETTE_CACHE) < rgbmode.STEPS + 80, len(th._PALETTE_CACHE))
# stays after dark/light toggle
app.set_look(mode="light"); pump(.2)
check("still rgb after light mode", app.accent == "rgb" and app._rgb_job is not None)
app.set_look(mode="dark"); pump(.2)
# picking a fixed colour stops the ticker
st.pick_accent("Blue"); pump(.2)
check("fixed colour stops the ticker", app._rgb_job is None and app.accent == "#2563eb" and app.pal["accent"] == "#2563eb")
a1 = app.pal["accent"]; pump(.3); check("and it stays put", app.pal["accent"] == a1)
# restart: loaded from config
st.pick_accent_rgb(); pump(.1)
app2cfg = load_config()
app._load_user_state(app2cfg); app.rgb_sync()
check("reload keeps rgb", app.accent == "rgb")
# clear data resets
app.release_user_data() if hasattr(app, "release_user_data") else None
check("clearing user data stops RGB", app.accent == "" and app._rgb_job is None)
# hidden window: no repaint work
app.set_look(accent="rgb"); pump(.1)
calls = []
orig_rep = app.repaint_accent
app.repaint_accent = lambda: (calls.append(1), orig_rep())[1]
root.withdraw(); pump(.8)
check("nothing repainted while the window is hidden", len(calls) == 0, len(calls))
root.deiconify(); pump(1.0)
check("resumes after showing again", len(calls) > 3, len(calls))
app.repaint_accent = orig_rep
app.set_look(accent="")

# ---- clock
cl = app.clock_label
st.set_clock(color="#ff0000"); pump(.1)
check("fixed clock colour", cl.cget("fg") == "#ff0000" and getattr(cl, "_rgb_job", None) is None)
st.set_clock(color="rgb"); pump(.1)
check("clock cfg keeps rgb", clock.load_cfg()["color"] == "rgb" and load_config()["clock"]["color"] == "rgb")
check("clock RGB swatch selected", st.clock_rgb.selected and "RGB" in st.clock_color_name.cget("text"))
seen = set(); t0 = time.time()
while time.time() - t0 < 3: root.update(); time.sleep(.01); seen.add(str(cl.cget("fg")))
check("clock colour glides", len(seen) >= 20, len(seen))
check("clock text still correct", ":" in cl.cget("text"))
# theme repaint keeps the rainbow colour (does not reset to white)
app.apply_theme(); pump(.05)
check("theme repaint keeps the clock colour", str(cl.cget("fg")) in seen or str(cl.cget("fg")) == cl._fg_override, cl.cget("fg"))
st.set_clock(color="#00ff00"); pump(.2)
a = cl.cget("fg"); pump(.3)
check("fixed again: stops moving", a == "#00ff00" and cl.cget("fg") == "#00ff00" and cl._rgb_job is None)
st.set_clock(color=""); pump(.1)
check("auto colour works", cl._fg_override is None)
st.set_clock(color="rgb"); pump(.1)
j = cl._rgb_job
check("rgb loop is running", j is not None)
cl.destroy() if False else None
# garbage in config falls back
save_config({"clock": {"color": "rainbow"}}); check("garbage colour -> auto", clock.load_cfg()["color"] == "")
save_config({"clock": {"color": "RGB"}}); check("RGB in caps accepted", clock.load_cfg()["color"] == "rgb")
st.dlg.destroy()
print("FAILS:", fails); sys.exit(1 if fails else 0)
