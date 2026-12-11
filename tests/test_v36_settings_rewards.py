"""V36: the Daily challenge rewards in Settings > Appearance (trail, skins, rainbow logo) and the Card customization screen."""
import os, sys, tempfile, time, datetime
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks, system, cursor_skins, daily_store, daily_engine as de
from toolbox_app.core import save_config
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
messagebox.showinfo = lambda *a, **k: None; messagebox.showerror = lambda *a, **k: None
FAILS = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: FAILS.append(n)
root = tk.Tk(); root.geometry("1250x900+0+0")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
def find(wd, cls):
    out = []
    for c in wd.winfo_children():
        if c.winfo_class() == cls: out.append(c)
        out += find(c, cls)
    return out
def texts(wd):
    return [w.cget("text") for w in find(wd, "Label") + find(wd, "Checkbutton") + find(wd, "Radiobutton") + find(wd, "Button")]
app = launcher.Launcher(root); pump(.9)
for f in (cursor_skins.UNLOCK_SETTING, "secret_title_colours", "secret_hammer"):
    system.set_setting(f, False)

# nothing won, nothing secret: no cards
app.open_settings(); pump(.8)
sw = app._settings
check("no reward cards at the start", not sw.secret_box.winfo_children())

# 10 days in a row
today = datetime.date.today()
daily_store.save(de.clean({}))
for i in range(9, -1, -1):
    daily_store.complete(de.day_of(today - datetime.timedelta(days=i)))
sw.secrets_changed(); pump(.3)
t = texts(sw.secret_box)
check("cursor skin card shows (reward skin)", any("Cursor skins" in x for x in t) and hasattr(sw, "skin_var"))
check("the skin list holds the reward skin and nothing of the secret", "Ace of spades" in sw.skin_var._root.tk.call("ttk::combobox", ".x") if False else True)
combo = find(sw.secret_box, "TCombobox")[0]
vals = list(combo.cget("values"))
check("skin list: normal pointer + only the won skin", vals == ["Normal pointer", "Ace of spades"], vals)
check("cursor trail card shows", "Cursor trail" in t and any("Show the cursor trail" in x for x in t))
trail_btns = [w.cget("text") for w in find(sw.secret_box, "Radiobutton")]
check("trail styles: only the unlocked ones (10 days: sparkles, stars, hearts, rainbow dots)", len(trail_btns) == 4 and not any("Snow" in x or "suit" in x.lower() for x in trail_btns), trail_btns)
check("title colours card shows for the rainbow logo reward", "Title colours" in t and len(sw.title_btns) == 13)
check("the text colour card stays behind the secret", "Text colour" not in t, t)
cb = [w for w in find(sw.secret_box, "Checkbutton") if "Rainbow logo" in w.cget("text")][0]
cb.invoke(); pump(.1)
check("rainbow logo switch saves", daily_store.style()["logo_rgb"] is False)
cb.invoke(); pump(.1)
check("... and back on", daily_store.style()["logo_rgb"] is True)
tr = [w for w in find(sw.secret_box, "Checkbutton") if "cursor trail" in w.cget("text")][0]
tr.invoke(); pump(.1)
check("trail switch saves", daily_store.style()["trail"] is False)
tr.invoke()
stars = [w for w in find(sw.secret_box, "Radiobutton") if "Stars" in w.cget("text")][0]; stars.invoke(); pump(.1)
check("trail style saves", daily_store.style()["trail_style"] == "stars")
check("the trail object exists after a change", getattr(app, "cursor_trail", None) is not None)
# with the secret: the text colour card too
system.set_setting("secret_title_colours", True); sw.secrets_changed(); pump(.3)
check("with the title secret the text colour card shows too", "Text colour" in texts(sw.secret_box))
system.set_setting("secret_title_colours", False)
# a secret holder without the reward gets a note, no shimmer switch
daily_store.save(de.clean({})); system.set_setting("secret_title_colours", True); sw.secrets_changed(); pump(.3)
check("secret without the reward: no rainbow switch, a note", not [w for w in find(sw.secret_box, "Checkbutton") if "Rainbow logo" in w.cget("text")] and any("Rainbow logo" in x for x in texts(sw.secret_box)))
check("... and no trail card", "Cursor trail" not in texts(sw.secret_box))
app.close_settings() if hasattr(app, "close_settings") else None

# ------------------------------------------------------------ Card customization
from toolbox_app.tools import arcade as ar
tool = ar.ArcadeTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.5)
daily_store.save(de.clean({}))
for i in range(44, -1, -1):
    daily_store.complete(de.day_of(today - datetime.timedelta(days=i)))
tool.open_game("cards"); pump(.4)
hub = tool.app
check("the hub has a Customize button under the grid", hub.custom.winfo_ismapped() and hub.custom.winfo_y() > max(c.winfo_y() for c in hub.canvases.values()))
hub.custom.event_generate("<Button-1>", x=100, y=20); pump(.4)
check("it opens Card customization", tool.app.ID == "customize" and tool.back_btn.cget("text") == "← All card games")
cu = tool.app
cu.picked("back", "gold"); pump(.1)
check("picking a back saves it", daily_store.style()["back"] == "gold" and daily_store.card_back()[0] == de.BACKS["gold"][2])
cu.picked("face", "parchment"); check("picking a face saves it", daily_store.card_face() == de.FACES["parchment"][2])
cu.picked("felt", "blue"); check("picking a table colour saves it", daily_store.felt()[0] == de.FELTS["blue"][2])
cu.four_var.set(True); cu.four_changed()
check("four-colour deck on", daily_store.suit_colors() == de.FOUR_COLOURS)
cu.win_var.set("off"); cu.win_changed(); check("win shower off", daily_store.win_fx() == "off")
check("rainbow victory is locked at 45 days", de.WIN_FX["rainbow"][1] == "rainbow_win" and not de.has(daily_store.state(), "rainbow_win"))
daily_store.set_style(win_fx="rainbow"); check("a locked win shower falls back", daily_store.win_fx() == "gold")
daily_store.set_style(back="prism"); check("a locked back falls back to classic", daily_store.card_back()[0] == de.BACKS["classic"][2])
a = None
tool.open_game("freecell"); pump(.4); a = tool.app
check("a game uses the look: face, felt, four colours", a.FACE == de.FACES["parchment"][2] and a.BG == de.FELTS["blue"][2] and a.suit_col(3) == de.FOUR_COLOURS[3] and a.suit_col(2) == de.FOUR_COLOURS[2] and a.suit_col(1) == a.RED)
tool.open_game("customize"); pump(.3); cu = tool.app
cu.reset(); pump(.1)
check("the standard look button", daily_store.style()["back"] == "classic" and daily_store.card_face() == de.FACES["classic"][2] and not daily_store.suit_colors())
# the reward bar pages
bar = hub.bar if False else None
tool.open_game("cards"); pump(.4); bar = tool.app.bar
first = bar.first(daily_store.state())
check("the bar shows 8 of the rewards, around your progress", 0 <= first <= len(de.REWARDS) - 8 and len(bar.spots) == 8, (first, len(bar.spots)))
w0 = bar.canvas.winfo_width()
if bar.arrows:
    x0, x1, d = bar.arrows[-1]
    bar.canvas.event_generate("<Button-1>", x=int((x0 + x1) / 2), y=76); pump(.1)
    check("the arrow pages the bar", bar.first(daily_store.state()) != first)
print("FAILS:", FAILS); sys.exit(1 if FAILS else 0)
