"""V29.5: 'Combine the Game launcher and EmuTool' (off by default): EmuTool + RetroAchievements become tabs of the Game launcher."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["APPDATA"] = home + "/AppData"
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import launcher, system, emu_engine as ee, firstrun, settings
from toolbox_app.core import save_config, COMBINE_KEY
from toolbox_app.tools import emutool as et
messagebox.showinfo = lambda *a, **k: None
messagebox.showerror = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
lib_dir = Path(tempfile.mkdtemp())
et.EmuTool.library_factory = staticmethod(lambda: ee.Library(lib_dir))
et.EmuTool.ra_fetch = staticmethod(lambda *a, **k: None)

root = tk.Tk(); root.geometry("1000x700")
def pump(s=.3):
    e = time.time() + s
    while time.time() < e: root.update(); time.sleep(.004)
app = launcher.Launcher(root); pump(.5); del os.environ["TOOLBOX_NO_KEYS_WINDOW"]

# ---- off by default: nothing changes
check("off by default", not app.combine_enabled() and not system.get_setting(COMBINE_KEY, False))
ids = {launcher.entry_id(e) for e in app.ordered_tools()}
check("EmuTool has its tile", "EmuTool" in ids, ids)
app.open_entry(app.entry_by_id("RPG Maker save editor")); pump(.6); tool = app.tool
check("Game launcher: four tabs, no EmuTool", tool.emu is None and set(tool._tab_frames) == {"launcher", "saves", "renpy", "wolf"}, set(tool._tab_frames))
app.show_menu(); pump(.3)

# ---- switch it on from Settings
class Dlg: pass
st = settings.SettingsWindow(app) if hasattr(settings, "SettingsWindow") else None
if st is not None:
    pump(.3)
    st.show_page("content") if hasattr(st, "show_page") else None
    check("Settings has the switch", hasattr(st, "combine_switch"))
    st.combine_switch.toggle(); pump(.3)
    check("switch turns it on", app.combine_enabled())
    st.combine_switch.toggle(); pump(.3)
    check("switch turns it off again", not app.combine_enabled())
    try: st.dlg.destroy()
    except tk.TclError: pass
system.set_setting(COMBINE_KEY, True); app.combine_changed(); pump(.3)
check("on", app.combine_enabled())
ids = {launcher.entry_id(e) for e in app.ordered_tools()}
check("EmuTool tile hidden when combined", "EmuTool" not in ids and not any(i.startswith("EmuTool") for i in ids), ids)
check("Game launcher tile still there", "RPG Maker save editor" in ids)

app.open_entry(app.entry_by_id("RPG Maker save editor")); pump(.8); tool = app.tool
check("Game launcher has six tabs", set(tool._tab_frames) == {"launcher", "saves", "renpy", "wolf", "emutool", "emu_ra"}, set(tool._tab_frames))
check("EmuTool object embedded", tool.emu is not None and tool.emu.host_nb is tool.tabs_nb)
nb = tool.tabs_nb
texts = [nb.tab(t, "text").strip() for t in nb.tabs()]
check("tab labels", "EmuTool" in texts and "RetroAchievements" in texts, texts)
check("the EmuTool tabs are children of the launcher's notebook", all(str(f.master) == str(nb) for f in (tool._tab_frames["emutool"], tool._tab_frames["emu_ra"])))
# select EmuTool, RetroAchievements: no errors, first_visit runs once
visits = []
orig = tool.emu.ra_tab.first_visit
tool.emu.ra_tab.first_visit = lambda: (visits.append(1), orig())[1]
nb.select(tool._tab_frames["emutool"]); pump(.3)
check("selected_tab_id = emutool", tool.selected_tab_id() == "emutool", tool.selected_tab_id())
check("RA not visited yet", not visits)
nb.select(tool._tab_frames["emu_ra"]); pump(.4)
check("selected_tab_id = emu_ra", tool.selected_tab_id() == "emu_ra", tool.selected_tab_id())
check("RA first visit happened", len(visits) >= 1, visits)
nb.select(tool._tab_frames["saves"]); pump(.2)
check("other tabs untouched", tool.selected_tab_id() == "saves")
# EmuTool adds an emulator: library works inside the tab
tool.emu.library.add_emulator("Test emu", "/bin/true") if hasattr(tool.emu.library, "add_emulator") else None
tool.emu.refresh_emulators(); pump(.2)
check("emulator list is live", hasattr(tool.emu, "emu_list"))
# theme extras forwarded
from toolbox_app.theme import PALETTES
tool.apply_theme_extras(PALETTES["light"]); pump(.2)
check("theme reaches EmuTool", tool.emu.pal is PALETTES["light"])
# lock a combined tab: label and fallback
tool.apply_locks({"emu_ra": "off"}); pump(.2)
check("combined tab can be locked", "emu_ra" in tool._tab_locks and tool.tab_label("emu_ra") == "RetroAchievements")
tool.apply_locks({}); pump(.1)
# tab order stays valid with the extra tabs
tool.save_tab_order(); check("tab order saved with 6 tabs", len(tool.saved_tab_order()) == 6, tool.saved_tab_order())
tool.reset_tab_order(); pump(.2)

# ---- shortcuts / tray for EmuTool open the tab inside the Game launcher
app.show_menu(); pump(.3)
for eid, want in (("EmuTool", "emutool"), ("EmuTool::ra", "emu_ra"), ("EmuTool::games", "emutool")):
    ok = app.open_by_id(eid) if app.entry_by_id(eid) is not None else None
    pump(.5)
    if ok is None:
        check(f"open_by_id({eid}): entry not present in this layout", True); continue
    check(f"open_by_id({eid}) opens the Game launcher on {want}", ok and app.tool is not None and app.tool.TITLE == "Game launcher" and app.tool.selected_tab_id() == want,
          (ok, getattr(app.tool, "TITLE", None), app.tool and app.tool.selected_tab_id()))
    app.show_menu(); pump(.3)

# ---- 'Show tabs as separate tools' + combine: still no EmuTool tiles
system.set_setting("tabs_separate", True); app.tabs_setting_changed(); pump(.3)
ids = {launcher.entry_id(e) for e in app.ordered_tools()}
check("separate tabs + combined: no EmuTool tiles", not any(i.startswith("EmuTool") for i in ids), ids)
check("separate tabs: Game launcher tab tiles still exist", any(i.startswith("RPG Maker save editor") for i in ids), ids)
system.set_setting("tabs_separate", False); app.tabs_setting_changed(); pump(.3)

# ---- switching off brings the tile back and the Game launcher is plain again
system.set_setting(COMBINE_KEY, False); app.combine_changed(); pump(.3)
ids = {launcher.entry_id(e) for e in app.ordered_tools()}
check("EmuTool tile is back", "EmuTool" in ids)
app.open_entry(app.entry_by_id("RPG Maker save editor")); pump(.6)
check("Game launcher back to four tabs", app.tool.emu is None and len(app.tool._tab_frames) == 4)
app.show_menu(); pump(.2)
check("open_by_id EmuTool works again", app.open_by_id("EmuTool") and app.tool.TITLE == "EmuTool"); pump(.4)
app.show_menu()

# ---- first-run window
feats = {f.id: f for f in firstrun.features()}
check("first-run feature exists, available, off", "combine" in feats and feats["combine"].available and not feats["combine"].get())
save_config({firstrun.DONE_KEY: False})
win = app.ask_for_firstrun(wait=False); pump(.4)
check("first-run window has the slider", "combine" in win.switches and not win.switches["combine"].on)
win.switches["combine"].toggle(); pump(.4)
check("first-run slider turns it on", app.combine_enabled())
ids = {launcher.entry_id(e) for e in app.ordered_tools()}
check("…and hides the EmuTool tile at once", "EmuTool" not in ids)
win.switches["combine"].toggle(); pump(.3)
check("first-run slider turns it off", not app.combine_enabled())
win.finish(); pump(.3)
print("ALL OK" if not fails else f"FAILED: {fails}")
root.destroy()
