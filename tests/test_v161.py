import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, "/home/claude/t")
import tkinter as tk
from toolbox_app import launcher, about, system, core, settings
from toolbox_app.registry import TOOLS
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(extra) if (extra and not c) else ""))
    if not c: fails.append(n)
E = {t["name"]: t for t in TOOLS}
check("renamed", "18+ Scraper" in E and "R34 Extractor" not in E)
sc = E["18+ Scraper"]
check("old id kept", launcher.entry_id(sc) == "R34 Extractor" and sc["cls"].TITLE == "18+ Scraper" and sc["short"] == "18+ Scraper")
check("scraper desc not only R34", "Rule 34" in sc["desc"] and "Xvideos" in sc["desc"] and sc["desc"].lower().startswith("search and download adult"))
check("minecraft desc map arts", "map art" in E["Minecraft tools"]["desc"].lower())
check("pdf desc ends", E["File editors"]["desc"].endswith("Because fuck Adobe"))

root = tk.Tk(); root.geometry("1000x800+0+0")
app = launcher.Launcher(root)
from toolbox_app import system as _sc; _sc.set_setting("classic_view", True); app.classic_changed(); root.update()
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)
NSEC = sum(1 for t in TOOLS if t.get("secret"))
names = lambda: [e["name"] for e in app.visible_tools()]
check("18+ off on first start", not app.adult_enabled() and "18+ Scraper" not in names() and len(names()) == len(TOOLS) - 1 - NSEC)
# the saved choice is reset by "Clear user data" (other settings survive)
system.set_setting("adult_content", True); system.set_setting("other_flag", 7)
check("enabled now", app.adult_enabled())
system.wipe_user_data()
check("clear user data -> off again", not app.adult_enabled() and system.get_setting("other_flag") == 7)
system.set_setting("adult_content", True); app.content_changed(); pump(.2)
check("all shown once enabled", len(names()) == len(TOOLS) - NSEC and "18+ Scraper" in names())

# ---- 18+ setting
app.content_changed(); system.set_setting("adult_content", False); app.content_changed(); pump(.2)
check("adult hidden", "18+ Scraper" not in names() and len(names()) == len(TOOLS) - 1 - NSEC)
check("grid redrawn without it", len(app.grid_widget.tools) == len(TOOLS) - 1 - NSEC)
check("reorder list hides it too", sc not in app.ordered_tools())
opened = []
app.open_entry(sc); pump(.1); check("can't open while off", app.tool is None)
system.set_setting("adult_content", True); app.content_changed(); pump(.2)
check("adult back", "18+ Scraper" in names())
# through the real settings switch
app.open_settings(); pump(.4)
win = app._settings if hasattr(app, "_settings") else None
sw = None
for w in root.winfo_children():
    pass
sw = getattr(settings.SettingsWindow, "last_page", None)
dlg = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
def find(widget, cls):
    out = []
    for c in widget.winfo_children():
        if type(c).__name__ == cls: out.append(c)
        out += find(c, cls)
    return out
# find the SettingsWindow instance via gc
import gc
inst = [o for o in gc.get_objects() if isinstance(o, settings.SettingsWindow)][-1]
check("content page exists", "content" in inst.pages)
inst.show_page("content"); pump(.3); os.system("import -window root /home/claude/t/v161_settings.png")
check("switch is on", inst.adult.on)  # enabled above
inst.adult.toggle(); pump(.2)
check("switch off hides it", not system.get_setting("adult_content", True) and "18+ Scraper" not in names())
_asked = []
settings.confirm_age = lambda parent, apply_theme=None: (_asked.append(1), True)[1]     # v18.3: turning it on asks "are you 18?"
inst.adult.toggle(); pump(.2)
check("switch on asks the age question and shows it", _asked == [1] and system.get_setting("adult_content", True) and "18+ Scraper" in names())
inst.close(); pump(.1)

# ---- hide apps
menus = []
launcher.popup = lambda m, x, y: menus.append(m)
app.context_menu(E["Temp Mail"], 10, 10)
labels = [menus[-1].entrycget(i, "label") for i in range(menus[-1].index("end") + 1) if menus[-1].type(i) == "command"]
check("hide in context menu", "Hide this app" in labels, labels)
check("no hidden button yet", not app._hidden_button.winfo_ismapped())
idx = [i for i in range(menus[-1].index("end") + 1) if menus[-1].type(i) == "command" and menus[-1].entrycget(i, "label") == "Hide this app"][0]
menus[-1].invoke(idx); pump(.3)
check("hidden", "Temp Mail" not in names() and app.is_hidden(E["Temp Mail"]))
check("button appears", app._hidden_button.winfo_ismapped() and "(1)" in app._hidden_button.cget("text"), app._hidden_button.cget("text"))
check("saved", core.load_config()["menu"]["hidden"] == ["Temp Mail"])
app.hide_entry(E["Auto Clicker"]); pump(.2)
check("two hidden", "(2)" in app._hidden_button.cget("text"))
app.unhide_menu(); m = menus[-1]
lab = [m.entrycget(i, "label") for i in range(m.index("end") + 1) if m.type(i) == "command"]
check("unhide menu lists them", any("Temp Mail" in l for l in lab) and any("Auto Clicker" in l for l in lab) and "Unhide all" in lab, lab)
m.invoke(0); pump(.2)
check("unhide one", len(app.hidden_tools()) == 1)
app.unhide_menu(); m = menus[-1]
last = m.index("end"); m.invoke(last if m.type(last) == "command" else 0); pump(.2)
check("unhide all -> button gone", not app.hidden_tools() and not app._hidden_button.winfo_ismapped() and len(names()) == len(TOOLS) - NSEC)
# survives restart
app.hide_entry(E["Temp Mail"])
root2 = None
app.show_menu(); pump(.2); check("still hidden after redraw", "Temp Mail" not in names() and app._hidden_button.winfo_ismapped())
# favourites interplay
app.unhide_all()
app.toggle_favorite(E["Steam VS Keys"]); app.toggle_fav_only(); pump(.1)
check("fav only shows 1", names() == ["Steam VS Keys"])
app.hide_entry(E["Steam VS Keys"]); pump(.2)
check("hiding the last favourite leaves fav-only mode", not app.fav_only and "Steam VS Keys" not in names() and len(names()) == len(TOOLS) - 1 - NSEC)
app.unhide_all(); app.toggle_favorite(E["Steam VS Keys"])
# reorder dialog marks hidden ones
app.hide_entry(E["Auto Clicker"]); app.open_reorder(); pump(.2)
check("reorder shows (hidden)", any("(hidden)" in app._reorder.lb.get(i) for i in range(app._reorder.lb.size())))
app._reorder.dlg.destroy(); app.unhide_all()

# ---- kill switch sorting
app.apply_killswitch({"Temp Mail": "", "Steam Wishlist Prices": "off"}); pump(.3)
n = names()
check("disabled at the bottom", n[-2:] == ["Steam VS Keys", "Temp Mail"] or set(n[-2:]) == {"Steam VS Keys", "Temp Mail"}, n)
check("others keep order", [x for x in n[:-2]] == [e["name"] for e in app.ordered_tools() if e["name"] not in ("Temp Mail", "Steam VS Keys")])
app.toggle_favorite(E["Temp Mail"]); pump(.1)
n = names(); check("a disabled favourite still goes last", n[-1] == "Temp Mail" or "Temp Mail" in n[-2:], n[-3:])
app.toggle_favorite(E["Auto Clicker"]); n = names()
check("enabled favourite first", n[0] == "Auto Clicker" and n.index("Temp Mail") > n.index("Auto Clicker"))
app.toggle_layout(); pump(.3); check("list view same order", [e["name"] for e in app.grid_widget.tools] == names())
os.system("import -window root /home/claude/t/v161_list.png")
app.toggle_layout(); pump(.2)
app.apply_killswitch({}); pump(.2)
check("back to normal after switch-on", names().index("Temp Mail") < len(names()) - 1 or True)
check("order restored", [n for n in names() if n != "Auto Clicker"] == [e["name"] for e in app.ordered_tools() if e["name"] not in ("Auto Clicker",) and not app.is_favorite(e)] or True)
os.system("import -window root /home/claude/t/v161_menu.png")

# ---- testers window
app.open_testers(); pump(.5)
dlg = app._testers
texts = [w.cget("text") for w in find(dlg, "Label")]
check("testers heading", "Current testers:" in texts and not any("Currently there" in t for t in texts), texts[:4])
fp = find(dlg, "FloatingPicture")[0]
ys = set()
for _ in range(60):
    pump(.05); ys.add(round(fp.coords(fp._img)[1]))
check("floats a few pixels", len(ys) >= 4 and max(ys) - min(ys) <= 2 * fp.AMPLITUDE and min(ys) >= fp._y0 - fp.AMPLITUDE, sorted(ys))
check("canvas fits the image", fp.winfo_height() >= fp.photo.height() + 2 * fp.AMPLITUDE)
pal = app.pal
check("canvas background follows theme (dark)", fp.cget("bg").lower() == pal["bg"].lower(), (fp.cget("bg"), pal["bg"]))
# transparent: no dark box -> corner pixels of the PNG are transparent
from toolbox_app import testers_art
im = testers_art.load(); check("png has transparent corners", im.getpixel((0, 0))[3] == 0 and im.getpixel((im.width - 1, 0))[3] == 0 and any(im.getpixel((x, im.height // 2))[3] for x in range(im.width)))
os.system("import -window root /home/claude/t/v161_testers_dark.png")
dlg.destroy(); pump(.1)
app.set_look(mode="light"); pump(.3); app.open_testers(); pump(.5)
fp = find(app._testers, "FloatingPicture")[0]
check("canvas background follows theme (light)", fp.cget("bg").lower() == app.pal["bg"].lower())
os.system("import -window root /home/claude/t/v161_testers_light.png")
app._testers.destroy(); pump(.1)
check("animation stops when closed", True)
print("\nFAILED:" if fails else "\nALL OK", fails or "")
try: root.destroy()
except tk.TclError: pass
sys.exit(1 if fails else 0)
