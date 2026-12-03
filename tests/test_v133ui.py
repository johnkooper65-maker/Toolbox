import os, sys, time, tempfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, theme, about, settings
from toolbox_app.core import load_config
from toolbox_app.registry import TOOLS
messagebox.showinfo = lambda *a, **k: None
assert [t["name"] for t in TOOLS if "lideshow" in t["name"]] == [], [t["name"] for t in TOOLS]   # (33.2: a tab of Image tools now)
root = tk.Tk(); root.geometry("820x700+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.6)
g = app.grid_widget
w0 = g._rects[0][2] - g._rects[0][0]; assert w0 == 132, w0
# ---- Ctrl + wheel zoom (Linux Button-4/5 with Control, Windows MouseWheel with delta)
c = g.canvas; c.focus_force(); pump(.1)
for _ in range(5): c.event_generate("<Control-Button-4>", x=100, y=100); pump(.05)
print("scale after 5 ctrl+wheel up:", app.menu_scale); assert abs(app.menu_scale - 1.5) < 1e-6
g = app.grid_widget; pump(.3)
w1 = g._rects[0][2] - g._rects[0][0]; print("tile width", w0, "->", w1); assert w1 == 198
assert load_config()["menu"]["menu_scale"] == 1.5
for _ in range(10): c.event_generate("<Control-Button-5>", x=100, y=100); pump(.03)
assert app.menu_scale == 0.5, app.menu_scale            # clamps at the minimum
for _ in range(30): c.event_generate("<Control-Button-4>", x=100, y=100); pump(.01)
assert app.menu_scale == 2.5
root.focus_force(); pump(.2); root.event_generate("<Control-Key-0>"); pump(.2); assert app.menu_scale == 1.0, app.menu_scale
root.event_generate("<Control-plus>"); pump(.1); assert app.menu_scale == 1.1
root.event_generate("<Control-minus>"); pump(.1); assert abs(app.menu_scale - 1.0) < 1e-6
# plain wheel still scrolls (no zoom)
before = app.menu_scale; c.event_generate("<Button-5>", x=100, y=100); pump(.1); assert app.menu_scale == before
print("ctrl+wheel OK")
# ---- settings sliders
app.open_settings(); pump(.5)
st = app._settings
st.show_page('size'); pump(.3)
st.menu_scale.set(200); pump(.4); assert app.menu_scale == 2.0, app.menu_scale
st.text_scale.set(150); pump(.5); assert app.text_scale == 1.5
lab = app.version_label; f = lab.cget("font"); print("version label font after text 150%:", f)
import tkinter.font as tkfont
assert tkfont.Font(root=root, font=f).actual("size") == 15, tkfont.Font(root=root, font=f).actual("size")
assert tkfont.nametofont("TkDefaultFont").actual("size") >= 14
tile = app.grid_widget._rects[0]; print("tile at 200% menu / 150% text:", tile[2]-tile[0], tile[3]-tile[1])
# a freshly opened tool also gets the text size
os.system("import -window root /home/claude/t/v133_big.png")
# Ctrl+wheel moves the settings slider
print("before", app.menu_scale)
for _ in range(3): app.grid_widget.canvas.event_generate("<Control-Button-5>", x=100, y=100); pump(.05); print("  step ->", app.menu_scale)
pump(.6); print("slider follows:", st.menu_scale.get(), "app", app.menu_scale, "pend", st._slide_after); assert st.menu_scale.get() == 170
st.text_scale.set(100); st.menu_scale.set(100); pump(.5)
assert app.text_scale == 1.0 and app.menu_scale == 1.0
assert tkfont.Font(root=root, font=app.version_label.cget("font")).actual("size") == 10
print("sliders OK")
# ---- list layout also scales
app.toggle_layout(); app.set_sizes(menu=1.5, text=1.3); pump(.4)
r = app.grid_widget._rects[0]; print("list row h:", r[3] - r[1]); os.system("import -window root /home/claude/t/v133_list.png")
app.set_layout("grid"); app.set_sizes(menu=0.6, text=0.8); pump(.4); os.system("import -window root /home/claude/t/v133_small.png")
app.set_sizes(menu=1.0, text=1.0)
# ---- custom colour scheme
st.pick_scheme_custom = None
import tkinter.colorchooser as cc
cc.askcolor = lambda **k: ((0, 0, 0), "#d946ef")
settings.colorchooser.askcolor = cc.askcolor
st.dlg.destroy(); app.open_settings(); pump(.3); st = app._settings
st.pick_scheme_custom = settings.SettingsWindow.pick_scheme_custom.__get__(st)
st.pick_scheme_custom(); pump(.3)
assert app.scheme == "Custom" and app.scheme_color == "#d946ef"
cfg = load_config(); assert cfg["scheme"] == "Custom" and cfg["scheme_color"] == "#d946ef"
pal = app.pal; print("custom palette:", pal["bg"], pal["accent"]); assert pal["accent"] == "#d946ef" and pal["bg"] != "#f3f4f6"
app.set_look(mode="dark"); print("dark custom bg:", app.pal["bg"]); pump(.2)
os.system("import -window root /home/claude/t/v133_custom.png")
app.set_look(mode="light", accent="#16a34a"); assert app.pal["accent"] == "#16a34a" and app.pal["bg"] == theme.build_palette("light", "Custom", None, "#d946ef")["bg"]
# restart keeps everything
app.set_sizes(menu=1.2, text=1.2)
root.destroy()
root = tk.Tk(); root.geometry("820x700+0+0"); app = launcher.Launcher(root); pump(.6)
assert (app.scheme, app.scheme_color, app.menu_scale, app.text_scale) == ("Custom", "#d946ef", 1.2, 1.2)
assert tkfont.Font(root=root, font=app.version_label.cget("font")).actual("size") == 12
print("persisted across restart OK")
# clear user data resets all of it
app.clear_user_data(); pump(.4)
assert (app.scheme, app.scheme_color, app.menu_scale, app.text_scale) == ("Default", "", 1.0, 1.0)
assert tkfont.Font(root=root, font=app.version_label.cget("font")).actual("size") == 10
print("clear data resets OK")
# ---- testers: special thanks
about.show_testers(root, app.apply_theme); pump(.5)
def walk(w):
    yield w
    for ch in w.winfo_children(): yield from walk(ch)
texts = [(x.text if isinstance(x, about.WaveText) else x.cget("text")) for t in root.winfo_children() if isinstance(t, tk.Toplevel) for x in walk(t) if isinstance(x, about.WaveText) or (x.winfo_class() == "Label" and x.cget("text"))]
print(texts); assert "and a special thanks to:" in texts and "Owen / @plague12445" in texts and "Current testers:" in texts
assert texts.index("BFF / @ewugh") < texts.index("Owen / @plague12445") and texts.index("Owen / @plague12445") > texts.index("and a special thanks to:") > texts.index("Kane / @kanethekid")
os.system("import -window root -crop 500x420+0+0 /home/claude/t/v133_testers.png")
print("V133 UI OK")
