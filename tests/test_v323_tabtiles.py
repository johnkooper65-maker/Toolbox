"""32.3: the OCR tab, Paint's tabs, Soundboard's tabs and the Mod manager's tabs have tiles of their own (Settings > Content >
'Show tabs as separate tools'), and each tile opens its tool showing only that tab."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import launcher, killswitch as ks, system
from toolbox_app.core import save_config
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1200x900+0+0")
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)  # SECRET_MM_BEFORE
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)
system.set_setting("tabs_separate", True); app.tabs_setting_changed(); pump(.4)
names = [e["name"] for e in app.visible_tools()]
for n in ("Text from pictures (OCR)", "Sprite sheet maker", "Animation maker", "Voice changer", "Soundboard", "Paint",
          "Deadlock mods", "Thunderstore mods", "CrossWorlds mods"):
    check(f"tile: {n}", n in names, names)
check("the one-piece Mod manager tile is gone", "Mod manager" not in names)
def entry(eid): return next(e for e in app.tool_entries() if launcher.entry_id(e) == eid)
for eid, tab in (("PDF Editor::ocr", "ocr"), ("Paint::sprites", "sprites"), ("Paint::anim", "anim"), ("Soundboard::voice", "voice"),
                 ("Mod manager::crossworlds", "crossworlds"), ("Mod manager::deadlock", "deadlock")):
    app.open_entry(entry(eid)); pump(.8); t = app.tool
    nb = t._tab_notebook
    vis = [tid for tid, f in t._tab_frames.items() if nb.tab(f, "state") != "hidden"]
    check(f"{eid} opens only its tab", vis == [tab] and t.selected_tab_id() == tab, vis)
    app.show_menu(); pump(.3)
# the id of a whole tool (favourite, shortcut, saved workspace window, "open with Paint") still opens it while its tabs are tiles
for eid, first in (("Paint", "Paint::paint"), ("Soundboard", "Soundboard::sounds"), ("Mod manager", "Mod manager::deadlock"), ("PDF Editor", "PDF Editor::pdf")):
    e = app.entry_by_id(eid)
    check(f"{eid}: the old id finds its first tab", e is not None and launcher.entry_id(e) == first, e and launcher.entry_id(e))
    check(f"{eid}: open_by_id works", app.open_by_id(eid) is True); pump(.6); app.show_menu(); pump(.3)
system.set_setting("tabs_separate", False); app.tabs_setting_changed(); pump(.3)
names = [e["name"] for e in app.visible_tools()]
check("switched off again: one tile per tool", "Mod manager" in names and "Voice changer" not in names)
root.destroy()
print("FAILED: %s" % fails if fails else "ALL OK"); sys.exit(1 if fails else 0)
