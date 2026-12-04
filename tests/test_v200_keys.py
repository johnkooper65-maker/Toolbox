import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ.pop("TOOLBOX_NO_KEYS_WINDOW", None)
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, apikeys, killswitch as ks, system
from toolbox_app.core import load_config, save_config
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
ks.check_async = lambda *a, **k: None
system.set_setting("adult_content", True)       # (v20.1: the 18+ keys only exist while this is on)
asked = []
def fake_yesno(title, msg, **k):
    asked.append((title, msg)); return answer["v"]
answer = {"v": False}
messagebox.askyesno = fake_yesno
messagebox.showinfo = lambda *a, **k: None

# ---------------------------------------------------------------- the list itself
ids = [k["id"] for k in apikeys.KEYS]
check("list holds Rule 34 (id + key), GG.deals and the Discord bot", ids == ["r34_user", "r34_key", "ggdeals", "steam_web", "discord", "giphy", "klipy", "virustotal", "elevenlabs", "curseforge", "nexus", "igdb_id", "igdb_secret", "fakeyou"], ids)
check("every entry has a link and a button text", all(k["url"].startswith("https://") and k["button"] for k in apikeys.KEYS))
check("they are saved under the keys the tools read", [k["cfg"] for k in apikeys.KEYS] == ["r34_user_id", "r34_api_key", "ggdeals_key", "steam_web_key", "discord_token", "giphy_key", "klipy_key", "virustotal_key", "elevenlabs_key", "curseforge_key", "nexus_key", "igdb_client_id", "igdb_client_secret", "fakeyou_key"])
check("all four missing on a fresh start", len(apikeys.missing()) == 4 and apikeys.should_prompt())
save_config({"ggdeals_key": "abc"})
check("missing() skips a stored one", [k["id"] for k in apikeys.missing()] == ["r34_user", "r34_key", "discord"])
check("tools named once each", apikeys.tools_without(apikeys.missing()) == ["18+ Scraper", "Discord scraper"], apikeys.tools_without(apikeys.missing()))
w = apikeys.warning_text(apikeys.missing())
check("warning names the slots and the tools", "Rule 34 API key" in w and "Discord bot token" in w and "Discord scraper" in w and "won't work properly" in w)
save_config({"ggdeals_key": ""})

# ---------------------------------------------------------------- first start
root = tk.Tk(); root.geometry("1000x800+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
def find(w, cls, text=None):
    out = []
    for c in w.winfo_children():
        if isinstance(c, cls) and (text is None or str(c.cget("text")) == text): out.append(c)
        out += find(c, cls, text)
    return out
pump(1.8)
win = getattr(app, "_keys_window", None)
check("the keys window opened by itself on the first start", win is not None and win.alive())
rows = win.rows
check("four rows", list(rows) == ids)
check("keys are hidden like passwords, the user ID is not", rows["r34_key"].entry.cget("show") == "•" and rows["ggdeals"].entry.cget("show") == "•" and rows["discord"].entry.cget("show") == "•" and rows["r34_user"].entry.cget("show") == "")
check("every empty slot has its get-key button", all(r.get_btn.winfo_manager() == "grid" for r in rows.values()))
check("eye on the secret rows only", rows["r34_user"].eye is None and all(rows[i].eye is not None for i in ("r34_key", "ggdeals", "discord")))
os.system("import -window root /home/claude/t/keys_window.png")
opened = []
import webbrowser; webbrowser.open = lambda u, *a, **k: opened.append(u)
rows["ggdeals"].get_btn.invoke()
check("the button opens the page", opened == ["https://gg.deals/api/"], opened)

rows["ggdeals"].var.set("SECRET-GG-KEY"); pump(.2)
check("filling a slot makes its button go away", rows["ggdeals"].get_btn.winfo_manager() == "" and rows["discord"].get_btn.winfo_manager() == "grid")
pump(.6)
check("and it is saved", load_config().get("ggdeals_key") == "SECRET-GG-KEY")
rows["ggdeals"].var.set(""); pump(.1)
check("emptying a slot brings the button back", rows["ggdeals"].get_btn.winfo_manager() == "grid")
rows["ggdeals"].var.set("SECRET-GG-KEY"); pump(.5)
rows["ggdeals"].eye.toggle(); pump(.1)
check("the eye shows the key", rows["ggdeals"].entry.cget("show") == "" and rows["ggdeals"].eye.shown)
rows["ggdeals"].eye.toggle(); pump(.1)
check("and hides it again", rows["ggdeals"].entry.cget("show") == "•")
# pasting the whole Rule 34 line
rows["r34_key"].var.set("&api_key=0123abcd4567&user_id=998877"); pump(.8)
check("pasted line is split into key and user ID", rows["r34_key"].var.get() == "0123abcd4567" and rows["r34_user"].var.get() == "998877", (rows["r34_key"].var.get(), rows["r34_user"].var.get()))
check("both saved", load_config().get("r34_api_key") == "0123abcd4567" and load_config().get("r34_user_id") == "998877")

# skipping with an empty slot warns
answer["v"] = False
win.skip(); pump(.1)
check("skipping with the Discord slot empty warns about it", len(asked) == 1 and "Discord bot token" in asked[0][1] and "Discord scraper" in asked[0][1] and "Rule 34 API key" not in asked[0][1], asked)
check("and 'No' keeps the window open, nothing marked done", win.alive() and not apikeys.prompt_done())
answer["v"] = True
win.skip(); pump(.2)
check("'Yes' closes it and it is not asked again", not win.alive() and apikeys.prompt_done())
check("ask_for_keys does nothing now", app.ask_for_keys(wait=False) is None)
rows_saved = (load_config().get("ggdeals_key"), load_config().get("r34_user_id"))
check("what was typed stays saved", rows_saved == ("SECRET-GG-KEY", "998877"))

# ---------------------------------------------------------------- Settings > Your data
app.open_settings() if hasattr(app, "open_settings") else None
pump(.4)
from toolbox_app.settings import SettingsWindow
sw = getattr(app, "_settings", None) or getattr(app, "settings_window", None)
if sw is None:
    for attr in dir(app):
        v = getattr(app, attr, None)
        if isinstance(v, SettingsWindow): sw = v
check("settings window opened", sw is not None)
sw.show_page("data"); pump(.4)
check("the page lists the four slots", list(sw.key_rows) == ids)
check("stored values are there but hidden", sw.key_rows["ggdeals"].var.get() == "SECRET-GG-KEY" and sw.key_rows["ggdeals"].entry.cget("show") == "•")
check("filled slots have no get button, empty ones do", sw.key_rows["ggdeals"].get_btn.winfo_manager() == "" and sw.key_rows["discord"].get_btn.winfo_manager() == "grid")
sw.key_rows["discord"].var.set("DISCORD-TOKEN"); pump(.6)
check("typing in settings saves for the tool", load_config().get("discord_token") == "DISCORD-TOKEN" and sw.key_rows["discord"].get_btn.winfo_manager() == "")
sw.dlg.update_idletasks()
os.system("import -window root /home/claude/t/keys_settings.png")
# the tool itself sees the stored values
from toolbox_app.registry import TOOLS
e = [t for t in TOOLS if t["name"] == "Discord scraper"][0]
sw.close(); pump(.2)
app.open_entry(e); pump(.5)
check("the Discord tool shows the token saved from Settings", app.tool.token_var.get() == "DISCORD-TOKEN")
app.show_menu(); pump(.3)

# ---------------------------------------------------------------- clearing the data = like a first start
app.clear_user_data(); pump(.3)
check("keys are gone after clearing", all(not load_config().get(k["cfg"]) for k in apikeys.KEYS))
check("and the window is due again", apikeys.should_prompt())
w2 = app.ask_for_keys(wait=False); pump(.3)
check("the window opens again after clearing the data", w2 is not None and w2.alive())
w2.rows["discord"].var.set("x"); pump(.6)
answer["v"] = True
w2.finish(); pump(.2)
check("closing it marks it done again", apikeys.prompt_done())
root.update()
print("FAILS:", fails)
sys.exit(1 if fails else 0)
