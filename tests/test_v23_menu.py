"""v23: Reminders keep-open default, the green 'running in the background' dot (hover note + right-click to close),
and the optional 'Show tabs as separate tools' setting."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks, menu, system
from toolbox_app.core import save_config, load_config
from toolbox_app.registry import TOOLS, expand_tab_entries

fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

ks.check_async = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
save_config({"keys_prompt_done": True, "settings": {"intro": False}})

root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)
popped = []
launcher.popup = lambda m, x, y: popped.append(m)
def entry(name): return next(e for e in app.tool_entries() if launcher.entry_id(e) == name)
def labels(m):
    out = []
    for i in range(m.index("end") + 1 if m.index("end") is not None else 0):
        try: out.append(m.entrycget(i, "label"))
        except tk.TclError: out.append(None)
    return out

# ======================================================================= Reminders: keep open by default
rem = entry("Reminders")
check("Reminders starts with 'keep open' switched on", app.is_keep_open(rem))
check("other tools don't", not app.is_keep_open(entry("Paint")) and not app.is_keep_open(entry("Soundboard")))
check("the choice is stored (so turning it off later sticks)", "Reminders" in app.custom["keep_open_seen"])
app.context_menu(rem, 10, 10); m = popped[-1]
check("its right-click menu shows 'Keep open' ticked", m._keep_var.get() is True)
app.open_entry(rem); pump(.4); t = app.tool
check("a freshly opened Reminders is already set to stay", t.keep_alive and "Reminders" in app.kept)
t.go_back(); pump(.3)
check("going back leaves Reminders running in the background", app.is_open(rem) and app.tool is None)

# turning it off sticks, even after a restart-like reload of the saved settings
check("switching it off works", app.set_keep_open(rem, False) and not app.is_keep_open(rem))
saved = load_config()
app._load_user_state(saved)
check("after reloading the settings it is still off", not app.is_keep_open(rem))
check("...and a newer launch doesn't switch it on again", "Reminders" not in app.custom["keep_open"])
app.set_keep_open(rem, True)
check("it can be switched on again by hand", app.is_keep_open(rem))
# a brand new saved state (older version, or after "clear data") gets the default
fresh = {"menu": {"names": {}, "icons": {}, "favorites": [], "hidden": [], "keep_open": [], "recent": []}}
app._load_user_state({**saved, **fresh})
check("an older save without the note gets the default", app.is_keep_open(rem))
app.release_user_data(); pump(.3)
check("clearing the data starts out with Reminders kept open again", app.is_keep_open(rem) and not app.kept)

# ======================================================================= the green dot
app.set_keep_open(entry("Dice & Coin"), True)
dice = entry("Dice & Coin")
app.open_entry(dice); pump(.4)
app.tool.go_back(); pump(.4)
g = app.grid_widget
check("the tool is running behind the menu", app.is_open(dice))
i = g.tools.index(dice)
check("its tile has a green dot with a known position", i in g._dot_rects, g._dot_rects)
others_with_dot = [j for j in g._dot_rects if j != i]
check("tiles of tools that aren't running have no dot", not [j for j in others_with_dot if not app.is_open(g.tools[j])])

def to_widget(cx, cy):
    c = g.canvas
    return int(cx - c.canvasx(0)), int(cy - c.canvasy(0))
def motion(cx, cy):
    x, y = to_widget(cx, cy)
    g.canvas.event_generate("<Motion>", x=x, y=y); root.update()
def tip_text():
    w = g.tip._win
    if w is None: return None
    texts = []
    def walk(x):
        for ch in x.winfo_children():
            if isinstance(ch, tk.Label): texts.append(str(ch.cget("text")))
            walk(ch)
    walk(w)
    return texts

x1, y1, x2, y2 = g._dot_rects[i]
motion((x1 + x2) / 2, (y1 + y2) / 2)
check("hovering the dot schedules a note", g.tip._after is not None or g.tip.visible)
pump(menu.TOOLTIP_DELAY_MS / 1000 + .5)
texts = tip_text()
check("after the delay the note says the app is running in the background", texts and "App is running in the background" in texts, texts)
check("the note also says how to close it", texts and any("Right-click" in t for t in texts), texts)
# move onto the rest of the tile: the normal description comes back
rx1, ry1, rx2, ry2 = g._rects[i]
motion(rx1 + 30, ry2 - 20)
pump(menu.TOOLTIP_DELAY_MS / 1000 + .5)
texts = tip_text()
check("moving off the dot shows the tool's own description again", texts and dice["desc"] in texts and "App is running in the background" not in texts, texts)
# and back onto the dot
motion((x1 + x2) / 2, (y1 + y2) / 2); pump(menu.TOOLTIP_DELAY_MS / 1000 + .5)
check("back on the dot: the note again", "App is running in the background" in (tip_text() or []))
# a tile that is not running never shows it
j = next(k for k, e in enumerate(g.tools) if not app.is_open(e))
jx1, jy1, jx2, jy2 = g._rects[j]
motion(jx1 + 14, jy1 + 14); pump(menu.TOOLTIP_DELAY_MS / 1000 + .5)
check("a tool that isn't running never shows the note", "App is running in the background" not in (tip_text() or []), tip_text())
g.canvas.event_generate("<Leave>"); root.update()

# ======================================================================= right-click: close the background process
popped.clear()
app.context_menu(dice, 10, 10); m = popped[-1]
ls = labels(m)
check("a running tool's menu offers closing the background process", any("Close background process" in (l or "") for l in ls), ls)
other = next(e for e in app.tool_entries() if not app.is_open(e))
popped.clear(); app.context_menu(other, 10, 10)
check("a tool that isn't running doesn't", not any("Close background process" in (l or "") for l in labels(popped[-1])))
tool = app.kept[launcher.entry_id(dice)]
idx = next(n for n, l in enumerate(ls) if l and "Close background process" in l)
m.invoke(idx); pump(.4)
check("choosing it stops the tool", not app.is_open(dice) and not tool.alive and launcher.entry_id(dice) not in app.kept)
check("its green dot is gone", app.grid_widget._dot_rects.get(app.grid_widget.tools.index(dice)) is None)
check("'keep open' itself stays on, so it can be opened and kept again", app.is_keep_open(dice))
app.open_entry(dice); pump(.3)
check("opening it again just works", app.tool is not None and app.tool.alive and app.tool is not tool)
app.tool.go_back(); pump(.3)
check("and it is kept again", app.is_open(dice))
# unsaved work asks first, and 'no' keeps it running
tool2 = app.kept[launcher.entry_id(dice)]
tool2.confirm_close = lambda: False
check("a tool that says 'wait, unsaved work' stays running", app.close_background(dice) is False and app.is_open(dice))
tool2.confirm_close = lambda: True
check("when it agrees, it closes", app.close_background(dice) is True and not app.is_open(dice))
check("closing something that isn't running is harmless", app.close_background(dice) is False)
# the multi-select menu
app.open_entry(dice); pump(.2); app.tool.go_back(); pump(.2)
popped.clear(); app.selection_context_menu([dice, other], 5, 5)
check("the multi-select menu offers it when one of them is running", any("Close background" in (l or "") for l in labels(popped[-1])))
popped.clear(); app.selection_context_menu([other, entry("Paint")], 5, 5)
check("...and not when none of them is", not any("Close background" in (l or "") for l in labels(popped[-1])))
app.close_background(dice); pump(.2)

# ======================================================================= tabs as separate tools (optional)
check("it is off by default", not app.tabs_separate() and system.get_setting("tabs_separate", False) is False)
check("with it off the menu holds exactly the normal tools", len(app.tool_entries()) == len(TOOLS) and not any(e.get("tab") for e in app.visible_tools()))
# settings switch
app.open_settings(); pump(.4)
w = app._settings
w.show_page("content"); pump(.2)
check("the Settings > Content page has the switch, switched off", hasattr(w, "tabs_switch") and w.tabs_switch.on is False)
w.tabs_switch.toggle(); pump(.4)
check("flipping it stores the setting", app.tabs_separate() and load_config()["settings"]["tabs_separate"] is True)
expanded = expand_tab_entries(TOOLS)
check("the menu now holds a tile per tab", len(app.visible_tools()) == len([e for e in expanded if not e.get("adult") and not e.get("secret")]), len(app.visible_tools()))
names = [e["name"] for e in app.visible_tools()]
check("tabs have their own names (Coin flipper, Map art, Macros ...)", all(n in names for n in ("Dice roller", "Coin flipper", "Map art", "Macros", "Steam random pick", "Lossless compress")), names)
check("tools without tabs are untouched", all(n in names for n in ("Paint", "Soundboard", "Reminders", "MP3 Player", "EmuTool")))
check("the one-piece tools they came from are gone", not any(n in names for n in ("Minecraft tools", "Dice & Coin", "Steam VS Keys", "AI Upscaler")), names)
check("18+ tabs stay hidden while 18+ is off", not any("Rule 34" in n or "Xvideos" in n for n in names))
w.dlg.destroy() if hasattr(w, "dlg") else None

# searching for a tab finds just it
app.set_query("coin") if hasattr(app, "set_query") else None
app.query = "coin"
found = [e["name"] for e in app.visible_tools()]
check("search finds the coin flipper tile", "Coin flipper" in found, found)
app.query = ""

# opening a tab tile opens just that tab
coin = entry("Dice & Coin::coin")
app.open_entry(coin); pump(.5); t = app.tool
nb = t._tab_notebook
vis = [tid for tid, f in t._tab_frames.items() if nb.tab(f, "state") != "hidden"]
check("the coin tile opens the tool with only the Coin tab", vis == ["coin"] and t.selected_tab_id() == "coin", vis)
check("the title is the tab's name", t.title_label.cget("text") == "Coin flipper" and "Coin flipper" in root.title())
t.animate = False
t.flip_coins(); pump(.2)
check("and it works", t.coin_label.cget("text") in ("Heads", "Tails"))
app.show_menu(); pump(.2)
mc = entry("Minecraft Tools::mapart")
app.open_entry(mc); pump(.6); t = app.tool
vis = [tid for tid, f in t._tab_frames.items() if t._tab_notebook.tab(f, "state") != "hidden"]
check("Minecraft's map art tile opens only Map art", vis == ["mapart"], vis)
app.show_menu(); pump(.2)

# hiding the tool hides its tab tiles; hiding one tab tile hides just it
app.hide_entry(coin); pump(.2)
names = [e["name"] for e in app.visible_tools()]
check("hiding one tab tile hides just that tile", "Coin flipper" not in names and "Dice roller" in names)
app.unhide_entry(coin)
app.hide_entry({"name": "Minecraft Tools", "id": "Minecraft Tools"}); pump(.2)
names = [e["name"] for e in app.visible_tools()]
check("a tool that was hidden before has its tab tiles hidden too", not any(n in names for n in ("Map art", "Minecraft skin downloader")))
app.unhide_entry({"name": "Minecraft Tools", "id": "Minecraft Tools"})

# kill switch: the whole tool, or a single tab
app.killed = {"Minecraft Tools": "maintenance"}
check("a tool the maintainer switched off disables its tab tiles", app.is_disabled(mc) and app.is_disabled(entry("Minecraft Tools::skin")) and not app.is_disabled(coin))
check("the notice quotes the maintainer's reason", "maintenance" in app.disabled_notice(mc))
app.killed = {"Minecraft Tools::skin": "no skins today"}
check("a single switched-off tab disables just its tile", app.is_disabled(entry("Minecraft Tools::skin")) and not app.is_disabled(mc))
app.killed = {}

# order: tab tiles stay where their tool was
order = [launcher.entry_id(e) for e in app.visible_tools()]
check("tab tiles of one tool sit next to each other, in tab order", order.index("Dice & Coin::coin") == order.index("Dice & Coin::dice") + 1)
check("Minecraft's four tabs are in order", [order.index("Minecraft Tools::" + k) for k in ("server", "skin", "coords", "mapart")] == sorted(order.index("Minecraft Tools::" + k) for k in ("server", "skin", "coords", "mapart")))

# keep-open per tab tile + the dot; shortcuts by id
app.set_keep_open(coin, True); app.open_entry(coin); pump(.3); app.tool.go_back(); pump(.3)
check("a tab tile can run in the background too, with its own dot", app.is_open(coin) and not app.is_open(entry("Dice & Coin::dice")))
check("a desktop shortcut / tray entry for a tab opens that tab", app.open_by_id("Dice & Coin::dice") is True and app.tool.selected_tab_id() == "dice")
app.show_menu(); pump(.2)

# switching the setting off again: the tab tiles go, tools running under them are closed, old ids still open the tool
kept_before = app.kept.get("Dice & Coin::coin")
check("(a tab tool is running)", kept_before is not None and kept_before.alive)
system.set_setting("tabs_separate", False); app.tabs_setting_changed(); pump(.3)
check("switching it off restores the normal menu", len(app.visible_tools()) == len([e for e in TOOLS if not e.get("adult") and not e.get("secret")]))
check("a tool that only had a tab tile is closed (its tile is gone)", not kept_before.alive and "Dice & Coin::coin" not in app.kept)
check("a shortcut to a tab opens the whole tool when tabs aren't separate", app.open_by_id("Dice & Coin::coin") is True and app.tool is not None and app.tool.only_tab is None)
check("...with every tab showing", all(app.tool._tab_notebook.tab(f, "state") != "hidden" for f in app.tool._tab_frames.values()))
app.show_menu(); pump(.2)

# 18+ on: the adult tool's tabs appear (and only then)
system.set_setting("adult_content", True); system.set_setting("tabs_separate", True); app.content_changed(); pump(.3)
names = [e["name"] for e in app.visible_tools()]
check("with 18+ on, the 18+ tool's tabs appear as tiles", "Rule 34 scraper" in names and "Xvideos downloader" in names, names)
check("every one of them is flagged 18+", all(e.get("adult") for e in app.tool_entries() if e.get("parent") == "R34 Extractor"))
system.set_setting("adult_content", False); system.set_setting("tabs_separate", False); app.content_changed(); pump(.2)

# the entries themselves
ex = expand_tab_entries(TOOLS)
ids = [launcher.entry_id(e) for e in ex]
check("entry ids are unique", len(ids) == len(set(ids)))
check("every tab entry has a name, a description, an icon that exists and a real tab", all(
    e["name"] and e["desc"] and e.get("icon") in menu.ICON_GLYPHS and e["tab"] in {t for t, _ in e["cls"].TABS}
    for e in ex if e.get("tab")))
from toolbox_app.registry import TAB_ENTRIES
# every tool that is listed in TAB_ENTRIES gets one tile per listed tab (tools like Paint/Soundboard, and the File editors'
# OCR tab, were never given a tile of their own and stay inside their tool)
check("every listed tab of every tabbed tool got a tile", all(
    {e["tab"] for e in ex if e.get("parent") == launcher.entry_id(t)} == set(TAB_ENTRIES[launcher.entry_id(t)])
    for t in TOOLS if launcher.entry_id(t) in TAB_ENTRIES and getattr(t["cls"], "TABS", None)))
check("every tab tile's icon draws", all(menu.render_icon_image(e).size == (menu.ICON_PX, menu.ICON_PX) for e in ex if e.get("tab")))

print("\nFAILED: %s" % fails if fails else "\nALL OK")
root.destroy()
sys.exit(1 if fails else 0)
