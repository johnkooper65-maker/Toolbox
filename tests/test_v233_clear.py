import os, sys, time, json, tempfile
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + ("" if c else f"  {extra}"))
    if not c: fails.append(n)
from toolbox_app import core, launcher, registry, settings
tmp = Path(tempfile.mkdtemp())
core.CONFIG_PATH = tmp / "cfg.json"
import toolbox_app.system as system
for m in (system, launcher, settings):
    if hasattr(m, "CONFIG_PATH"): m.CONFIG_PATH = core.CONFIG_PATH
core.DATA_DIR = tmp / "data"
core.CONFIG_PATH.write_text(json.dumps({"mp3player": {"sort": "album"}, "paint": {"x": 1}, "soundboard": {"a": 1}, "emutool": {"ra_user": "bob"},
    "steam_id": "pred", "steam_web_key": "SECRET", "discord_token": "TOK", "reminders": [{"t": 1}], "theme": "dark", "settings": {"intro": False}}))
check("delete_config_keys only removes what it is told", core.delete_config_keys(["nope"]) == [] and "paint" in core.load_config())

yes = {"v": True}
import tkinter.messagebox as mb
asked = []
mb.askyesno = lambda *a, **k: (asked.append(a), yes["v"])[1]
mb.showinfo = lambda *a, **k: asked.append(("info",) + a)
root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.4)
app.open_settings(); pump(.3)
win = app._settings
win.show_page("tools") if hasattr(win, "show_page") else None
pump(.3)
names = [e.get("id", e["name"]) for e in app.ordered_tools()]
check("every tool has a clear button", set(win.clear_buttons) == set(names), set(names) - set(win.clear_buttons))
check("a tool with saved settings: enabled", str(win.clear_buttons["Paint"]["state"]) == "normal")
check("a tool with nothing saved: disabled", str(win.clear_buttons["Dice & Coin"]["state"]) == "disabled" and win.clear_buttons["Dice & Coin"]["text"] == "Nothing saved")
# cancel
yes["v"] = False
win.clear_buttons["Paint"].invoke(); pump(.1)
check("saying no keeps the settings", "paint" in core.load_config())
yes["v"] = True
win.clear_buttons["Paint"].invoke(); pump(.2)
cfg = core.load_config()
check("Paint's settings are gone", "paint" not in cfg)
check("other tools' settings stay", "mp3player" in cfg and "soundboard" in cfg and "emutool" in cfg)
check("keys, data and menu settings stay", cfg.get("steam_web_key") == "SECRET" and cfg.get("discord_token") == "TOK" and cfg.get("reminders") and cfg.get("theme") == "dark" and (cfg.get("settings") or {}).get("intro") is False)
check("button shows nothing left to clear", str(win.clear_buttons["Paint"]["state"]) == "disabled")
win.clear_buttons["Steam Wishlist Prices"].invoke(); pump(.1)
check("Steam clears its id but not its API key", "steam_id" not in core.load_config() and core.load_config().get("steam_web_key") == "SECRET")
# a tool kept open behind the menu is closed first, so it can't write its old settings back
entry = next(e for e in app.all_tools() if e["name"] == "MP3 Player")
app.open_entry(entry); pump(.5)
app.set_keep_open(entry, True); app.show_menu(); pump(.4)
check("mp3 is running in the background", app.is_open(entry))
win.clear_buttons["MP3 Player"].invoke(); pump(.4)
check("clearing closed it and removed settings", not app.is_open(entry) and "mp3player" not in core.load_config() and "MP3 Player" not in app.kept, list(app.kept))
check("its keep-open choice is untouched", app.is_keep_open(entry))
root.destroy()
print("ALL OK" if not fails else f"{len(fails)} FAILURE(S): {fails}")
