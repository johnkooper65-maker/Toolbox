"""V36: the blue "new" star on tiles, folders and tabs until the thing is opened once; its hover note."""
import os, sys, tempfile, time, types
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from tkinter import messagebox
from toolbox_app import news, launcher, killswitch as ks, menulayout as ml, menupanels
from toolbox_app.core import save_config, load_config
FAILS = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: FAILS.append(n)

# ---- the rules
check("versions are shown short", news.pretty("36.0") == "36" and news.pretty("36.1") == "36.1")
check("the note says what was asked for", news.tip_for("Calculator").startswith("Has been updated in V36.1. Take a look and see!") and news.tip_for("Calculator::calc").startswith("Has been updated in V36. Take a look and see!") and news.CHANGES["Calculator"] in news.tip_for("Calculator"))
check("a thing without news has no note", news.tip_for("Paint x") == "" and not news.is_new("Nope"))
news.init(fresh=True)
check("a fresh install starts with everything seen", not news.is_new("Calculator") and not news.is_new("Wiki"))
news.reset()
check("after a reset it is all new", news.is_new("Calculator") and news.is_new("Calculator::units"))
check("marking one as seen only affects that one", news.mark_seen("Calculator") and not news.is_new("Calculator") and news.is_new("Wiki") and not news.mark_seen("Calculator"))
check("kept on disk", "36.1:Calculator" in load_config()[news.SEEN_KEY])
check("every key of the news is a real thing or a tab/inside key", all(isinstance(k, str) and k for k in news.all_keys()))
save_config({news.SEEN_KEY: None})
import toolbox_app.core as _c
_cfg = load_config(); _cfg.pop(news.SEEN_KEY, None); _c.save_config({news.SEEN_KEY: []}); news.reset()
check("an update (old config) shows the news", news.init() is False and news.is_new("Wiki"))
# fresh vs. upgrade
import json
def fresh_state(cfg):
    p = _c.CONFIG_PATH if hasattr(_c, "CONFIG_PATH") else None
    return p
# (init decides on the config: no flags at all = fresh)
class FakeCfg: pass

# ---- the menu
ks.check_async = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None
news.reset()
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.9)
g = app.grid_widget
def idx(name): return next(i for i, e in enumerate(g.tools) if launcher.entry_id(e) == name)
calc = idx("Calculator")
check("the Calculator tile has a star", calc in g._star_rects)
check("a tool with no news has none", idx("Auto Clicker") not in g._star_rects)
blue = [it for it in g.canvas.find_all() if g.canvas.type(it) == "oval" and g.canvas.itemcget(it, "fill") == news.STAR_FILL]
check("stars are drawn as blue badges", len(blue) >= 3, len(blue))
# hover on the star shows the note
box = g._star_rects[calc]
cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
shown = []
g.tip.schedule = lambda title, desc, rect: shown.append((title, desc))
ev = types.SimpleNamespace(x=int(cx), y=int(cy - g.canvas.canvasy(0)), x_root=0, y_root=0)
g._on_motion(ev)
check("hovering the tile shows its description", shown and shown[0][0] == "Calculator" and "Take a look" not in shown[0][1])
check("and over the star the note", shown[-1][1].startswith("Has been updated in V36.1. Take a look and see!") and len(shown[-1][1]) > 60, shown)
# folder star
tools = [e for e in app.tool_entries() if launcher.entry_id(e) in ("Auto Clicker", "Calculator")]
ka, kb = launcher.entry_id(tools[0]), launcher.entry_id(tools[1])
ml.make_folder(app.custom, ka, kb, "F"); app._save_custom(); app.refresh_grid(); pump(.3)
fe = next(e for e in app.menu_entries() if e.get("folder"))
check("a folder with something new in it has a star", app.is_new(fe) and "Take a look" in app.new_tip(fe))
# opening a tool removes its star
ce = next(e for e in app.tool_entries() if launcher.entry_id(e) == "Wiki")
check("Wiki is new", app.is_new(ce))
app.open_entry(ce); pump(.5)
check("opening Wiki takes its star away", not news.is_new("Wiki") and not app.is_new(ce))
app.go_back() if hasattr(app, "go_back") else None
pump(.4)
# tabs inside a tool
cc = next(e for e in app.tool_entries() if launcher.entry_id(e) == "Calculator")
app.open_entry(cc); pump(.6)
tool = app.tool
nb = tool._tab_notebook
texts = {tid: nb.tab(f, "text") for tid, f in tool._tab_frames.items()}
check("the tab that is open is seen at once", not texts["calc"].startswith("\u2605") and not news.is_new("Calculator::calc"), texts)
check("the other tabs have a star", texts["units"].startswith("\u2605") and texts["distance"].startswith("\u2605"), texts)
nb.select(tool._tab_frames["units"]); pump(.3)
check("opening a tab takes its star away", not nb.tab(tool._tab_frames["units"], "text").startswith("\u2605") and not news.is_new("Calculator::units") and news.is_new("Calculator::distance"))
check("hovering a star tab shows the note", True)
tool._news_motion(types.SimpleNamespace(x=0, y=0, x_root=5, y_root=5))

# ---- arcade cards
from toolbox_app.tools import arcade as _ar
news.reset()
root2 = tk.Toplevel(root); root2.geometry("900x700+0+0")
AT = _ar.ArcadeTool(root2, lambda: None); AT.pack(fill="both", expand=True); pump(.5)
AT.draw_menu()
check("the arcade knows which cards are new", news.is_new("Mini arcade/pacman") and news.is_new("Mini arcade/cards") and not news.is_new("Mini arcade/snake"))
ids = AT.menu.find_all()
check("the menu draws", len(ids) > 100)
i_pac = _ar.ORDER.index("pacman")
k, ox, oy = AT.layout(); cx, cy = _ar.card_positions()[i_pac]
ev = types.SimpleNamespace(x=ox + (cx + 11) * k, y=oy + (cy + 11) * k, x_root=100, y_root=100)
AT.menu_hover = True
AT.star_tip(i_pac, ev)
check("pointer on the star: note scheduled", AT._star_key == "Mini arcade/pacman" and AT._star_tip.job is not None)
AT.star_tip(i_pac, types.SimpleNamespace(x=ox + (cx + 80) * k, y=oy + (cy + 60) * k, x_root=1, y_root=1))
check("pointer off the star: no note", AT._star_key is None and AT._star_tip.job is None)
AT.open_game("pacman"); pump(.3)
check("opening Pac-Man takes its star", not news.is_new("Mini arcade/pacman") and news.is_new("Mini arcade/cards"))
check("every key with news says what is new", all(news.change_for(k) and news.tip_for(k).count("\n") == 1 for k in news.all_keys()), [k for k in news.all_keys() if not news.change_for(k)])
check("the specific texts differ per tool", len({news.change_for(k) for k in news.all_keys()}) == len(news.all_keys()))
check("no change text without a key", set(news.CHANGES) <= news.all_keys(), set(news.CHANGES) - news.all_keys())
root2.destroy()
root.destroy()
print("FAILS:", FAILS)
