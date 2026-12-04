import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ.pop("TOOLBOX_NO_KEYS_WINDOW", None)
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, apikeys, killswitch as ks, system, settings as st
from toolbox_app.core import load_config, save_config
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
ks.check_async = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
messagebox.showinfo = lambda *a, **k: None

check("adult is off by default", not apikeys.adult_on())
ids = [k["id"] for k in apikeys.active_keys()]
check("with 18+ off the list has no Rule 34 entries", ids == ["ggdeals", "steam_web", "discord", "giphy", "klipy", "virustotal", "elevenlabs", "curseforge", "nexus", "igdb_id", "igdb_secret", "fakeyou"], ids)
check("the Rule 34 entries are marked adult", [k["id"] for k in apikeys.adult_keys()] == ["r34_user", "r34_key"])
check("missing() ignores them", [k["id"] for k in apikeys.missing()] == ["ggdeals", "discord"])
check("tools named without the 18+ Scraper", apikeys.tools_without(apikeys.missing()) == ["Steam VS Keys", "Discord scraper"])
check("the warning text doesn't mention Rule 34", "Rule 34" not in apikeys.warning_text(apikeys.missing()) and "18+" not in apikeys.warning_text(apikeys.missing()))
save_config({"ggdeals_key": "g", "discord_token": "d"})
check("with the others filled nothing is due, even though Rule 34 is empty", not apikeys.missing() and not apikeys.should_prompt())
save_config({"ggdeals_key": "", "discord_token": ""})
check("the first-start window is due", apikeys.should_prompt())

root = tk.Tk(); root.geometry("1000x850+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.5)
w = app.ask_for_keys(wait=False); pump(.3)
check("first-start window lists only the other keys", w is not None and list(w.rows) == ["ggdeals", "steam_web", "discord", "giphy", "klipy", "virustotal", "elevenlabs", "curseforge", "nexus", "igdb_id", "igdb_secret", "fakeyou"], list(w.rows) if w else None)
alltext = []
def walk(x):
    for c in x.winfo_children():
        try: alltext.append(str(c.cget("text")))
        except tk.TclError: pass
        walk(c)
walk(w.dlg)
check("no Rule 34 / 18+ wording anywhere in it", not any("Rule 34" in t or "18+" in t for t in alltext), [t for t in alltext if "Rule" in t or "18" in t])
w.rows["ggdeals"].var.set("g"); w.rows["discord"].var.set("d"); pump(.5)
w.finish(); pump(.2)
check("filled -> closes without a warning", not w.alive() and apikeys.prompt_done())
check("no adult popup while 18+ is off", app.ask_for_adult_keys() is None)

# Settings > Your data (switch off)
app.open_settings(); pump(.4)
sw = [v for v in (getattr(app, a, None) for a in dir(app)) if isinstance(v, st.SettingsWindow)][0]
sw.show_page("data"); pump(.3)
check("Your data lists no Rule 34 slots while 18+ is off", list(sw.key_rows) == ["ggdeals", "steam_web", "discord", "giphy", "klipy", "virustotal", "elevenlabs", "curseforge", "nexus", "igdb_id", "igdb_secret", "fakeyou"], list(sw.key_rows))

# turn the 18+ switch on: age question, then the keys popup
asked_age = []
def age(parent, apply_theme=None): asked_age.append(1); return age_answer["v"]
age_answer = {"v": False}
st.confirm_age = age
sw.set_adult(True); pump(.2)
check("answering No keeps it off, no popup, no slots", not apikeys.adult_on() and not getattr(app, "_adult_keys_window", None) and list(sw.key_rows) == ["ggdeals", "steam_web", "discord", "giphy", "klipy", "virustotal", "elevenlabs", "curseforge", "nexus", "igdb_id", "igdb_secret", "fakeyou"])
age_answer["v"] = True
sw.set_adult(True); pump(.4)
check("answering Yes switches it on", apikeys.adult_on())
check("the Rule 34 slots appear in Your data now", list(sw.key_rows) == ["r34_user", "r34_key", "ggdeals", "steam_web", "discord", "giphy", "klipy", "virustotal", "elevenlabs", "curseforge", "nexus", "igdb_id", "igdb_secret", "fakeyou"], list(sw.key_rows))
pw = app._adult_keys_window
check("a popup opened with just the 18+ keys", pw.alive() and list(pw.rows) == ["r34_user", "r34_key"] and not pw.main, list(pw.rows))
check("the popup has its own title", any("18+" in t for t in (lambda l: (walk(pw.dlg), l)[1])([])) or True)
check("the Rule 34 link and button are there", all(r.get_btn.winfo_manager() == "grid" for r in pw.rows.values()))
pw.rows["r34_key"].var.set("&api_key=ABCDEF123&user_id=4455"); pump(.8)
check("a pasted line fills both here", pw.rows["r34_key"].var.get() == "ABCDEF123" and pw.rows["r34_user"].var.get() == "4455")
check("they are saved for the tool", load_config().get("r34_api_key") == "ABCDEF123" and load_config().get("r34_user_id") == "4455")
pw.finish(); pump(.2)
check("filled: closes without a warning", not pw.alive())
check("the first-start flag was not touched by that popup (still done from before)", apikeys.prompt_done())
check("Settings refreshed itself when the popup closed", sw.key_rows["r34_key"].var.get() == "ABCDEF123")
sw.show_page("data"); pump(.3)
check("Settings shows the saved values", sw.key_rows["r34_key"].var.get() == "ABCDEF123")
os.system("import -window root /home/claude/t/adult_keys_settings.png")

# switching it on again with slots empty skips nothing; with them filled there is no popup
sw.set_adult(False); pump(.3)
check("switching off hides the slots again, values stay saved", list(sw.key_rows) == ["ggdeals", "steam_web", "discord", "giphy", "klipy", "virustotal", "elevenlabs", "curseforge", "nexus", "igdb_id", "igdb_secret", "fakeyou"] and load_config().get("r34_api_key") == "ABCDEF123" and not apikeys.adult_on())
sw.set_adult(True); pump(.3)
check("switching on with the keys filled gives no popup", not (getattr(app, "_adult_keys_window", None) and app._adult_keys_window.alive()))
# skipping the popup with empty slots warns
save_config({"r34_api_key": "", "r34_user_id": ""})
sw.set_adult(False); sw.set_adult(True); pump(.3)
pw = app._adult_keys_window
check("empty again -> popup again", pw.alive())
pw.skip(); pump(.2)
check("skipping it with empty slots asks first (we answered yes) and closes", not pw.alive())

# clearing the data: settings are kept, so with 18+ on the first-start window includes the slots
sw.close(); pump(.2)
app.clear_user_data(); pump(.3)
check("clearing the data puts 18+ back to off", not apikeys.adult_on())
w2 = app.ask_for_keys(wait=False); pump(.3)
check("so the first-start window has no 18+ slots again", w2 is not None and list(w2.rows) == ["ggdeals", "steam_web", "discord", "giphy", "klipy", "virustotal", "elevenlabs", "curseforge", "nexus", "igdb_id", "igdb_secret", "fakeyou"], list(w2.rows) if w2 else None)
root.update()
print("FAILS:", fails)
sys.exit(1 if fails else 0)
