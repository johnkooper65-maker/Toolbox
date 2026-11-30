import os, sys, time, json, tempfile
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + ("" if c else f"  {extra}"))
    if not c: fails.append(n)
from toolbox_app import core, launcher, registry, settings, cyoc_engine as ce
import toolbox_app.system as system
tmp = Path(tempfile.mkdtemp())
core.CONFIG_PATH = tmp / "cfg.json"
for m in (system, launcher, settings):
    if hasattr(m, "CONFIG_PATH"): m.CONFIG_PATH = core.CONFIG_PATH
core.DATA_DIR = tmp / "data"
core.CONFIG_PATH.write_text(json.dumps({"settings": {"intro": False, "secret_cyoc": True}}))
lib = ce.Library(core.DATA_DIR / "cyoc")
site = ce.CyocSite()
e = lib.add(site, "1", "https://www.cyoc.net/interactives/chapter_1.html", "Tale")
st = lib.story(e["id"])
st.chapters["1"] = {"title": "A", "text": "x" * 80, "choices": [], "parent": None}
st.chapters["2"] = {"title": "B", "text": "y" * 80, "choices": [], "parent": None}
lib.save_story(st)
import tkinter.messagebox as mb
yes = {"v": True}; asked = []
mb.askyesno = lambda *a, **k: (asked.append(a), yes["v"])[1]
mb.showinfo = lambda *a, **k: asked.append(("info",) + a)
root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.4)
entry = next(x for x in app.all_tools() if x["name"] == "CYOC reader")
check("2 chapters saved", app.saved_data_count(entry) == 2, app.saved_data_count(entry))
app.open_settings(); pump(.3)
win = app._settings
win.show_page("tools") if hasattr(win, "show_page") else None
pump(.3)
print(sorted(win.clear_buttons)[:50], [k for k in win.clear_buttons if "CY" in k])
check("CYOC row has an erase button", "CYOC reader" in win.erase_buttons and win.erase_buttons["CYOC reader"]["text"] == "Erase saved chapters", list(win.erase_buttons))
check("only that tool has one", list(win.erase_buttons) == ["CYOC reader"], list(win.erase_buttons))
check("erase enabled, clear enabled", str(win.erase_buttons["CYOC reader"]["state"]) == "normal" and str(win.clear_buttons["CYOC reader"]["state"]) == "normal")
yes["v"] = False
win.erase_buttons["CYOC reader"].invoke(); pump(.1)
check("no keeps chapters", app.saved_data_count(entry) == 2)
yes["v"] = True
win.erase_buttons["CYOC reader"].invoke(); pump(.2)
check("erase removes chapters, story stays", app.saved_data_count(entry) == 0 and len(ce.Library(core.DATA_DIR / "cyoc").entries) == 1)
check("erase disabled now, clear disabled (nothing else saved)", str(win.erase_buttons["CYOC reader"]["state"]) == "disabled" and str(win.clear_buttons["CYOC reader"]["state"]) == "disabled", (win.erase_buttons["CYOC reader"]["state"], win.clear_buttons["CYOC reader"]["state"]))
# clear settings also erases
st = lib.story(e["id"]) or lib.story(e["id"])
lib2 = ce.Library(core.DATA_DIR / "cyoc"); st = lib2.story(e["id"]); st.chapters["1"] = {"title": "A", "text": "x"*80, "choices": [], "parent": None}; lib2.save_story(st)
win._update_clear_button(entry, "CYOC reader")
check("clear enabled with only chapters saved", str(win.clear_buttons["CYOC reader"]["state"]) == "normal")
win.clear_buttons["CYOC reader"].invoke(); pump(.2)
check("Clear settings erased chapters too", app.saved_data_count(entry) == 0)
check("dialog mentions chapters", any("chapters" in str(a[1] if a and a[0]!="info" else "") or any("chapters" in str(x) for x in a) for a in asked))
print("FAILS:", fails); sys.exit(1 if fails else 0)
