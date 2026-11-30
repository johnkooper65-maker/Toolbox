"""v23.3: RetroAchievements tab (engine + UI), all against a fake server."""
import os, sys, time, json, tempfile, io, urllib.error
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + ("" if c else f"  {extra}"))
    if not c: fails.append(n)
from toolbox_app import ra_engine as ra, launcher, killswitch as ks
from toolbox_app.core import save_config, load_config
ks.check_async = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None
tmp = Path(tempfile.mkdtemp()); ra.IMAGE_FOLDER = tmp / "img"
KEY = "A" * 32

# ---- typed input
check("user from a profile link", ra.clean_user("https://retroachievements.org/user/Some_Name?x=1") == "Some_Name")
check("user from @name / spaces", ra.clean_user("  @Bob99 ") == "Bob99")
check("garbage user rejected", ra.clean_user("a b/c") == "" and ra.clean_user("") == "")
check("key cleaned", ra.clean_key(' "%s" ' % KEY) == KEY and ra.clean_key("y=" + KEY) == KEY and ra.clean_key("short") == "")

# ---- fake server
SUMMARY = {"User": "Xelnia", "ULID": "01X", "MemberSince": "2021-12-20 03:13:20", "TotalPoints": 8317, "TotalSoftcorePoints": 0,
           "TotalTruePoints": 26760, "Rank": 4616, "TotalRanked": 45654, "UserPic": "/UserPic/Xelnia.png", "Status": "Online",
           "RichPresenceMsg": "Fighting the boss in Level 3",
           "RecentlyPlayedCount": 2, "RecentlyPlayed": [
               {"GameID": 1, "ConsoleName": "SNES/Super Famicom", "Title": "Super Metroid", "ImageIcon": "/Images/001.png", "LastPlayed": "2026-11-25 20:00:00", "AchievementsTotal": 50},
               {"GameID": 2, "ConsoleName": "PlayStation", "Title": "Crash Bandicoot", "ImageIcon": "/Images/002.png", "LastPlayed": "2026-11-20 10:00:00", "AchievementsTotal": 40}],
           "RecentAchievements": {"1": {"11": {"ID": 11, "GameID": 1, "GameTitle": "Super Metroid", "Title": "Morph Ball", "Description": "Find the morph ball", "Points": 5, "BadgeName": "00011", "DateAwarded": "2026-11-25 19:00:00", "HardcoreAchieved": 1},
                                        "12": {"ID": 12, "GameID": 1, "GameTitle": "Super Metroid", "Title": "Bombs", "Description": "Get bombs", "Points": 10, "BadgeName": "00012", "DateAwarded": "2026-11-25 19:30:00", "HardcoreAchieved": 0}}},
           "LastGame": {"ID": 1, "Title": "Super Metroid", "ConsoleName": "SNES/Super Famicom"},
           "Awarded": {"1": {"NumPossibleAchievements": 50, "NumAchieved": 25, "NumAchievedHardcore": 20}}}
PROGRESS = {"Count": 4, "Total": 4, "Results": [
    {"GameID": 1, "Title": "Super Metroid", "ImageIcon": "/Images/001.png", "ConsoleName": "SNES/Super Famicom", "MaxPossible": 50, "NumAwarded": 25, "NumAwardedHardcore": 20, "MostRecentAwardedDate": "2026-11-25T19:30:00+00:00", "HighestAwardKind": None},
    {"GameID": 2, "Title": "Crash Bandicoot", "ImageIcon": "/Images/002.png", "ConsoleName": "PlayStation", "MaxPossible": 40, "NumAwarded": 40, "NumAwardedHardcore": 40, "MostRecentAwardedDate": "2026-11-20T10:00:00+00:00", "HighestAwardKind": "mastered"},
    {"GameID": 3, "Title": "Sonic", "ImageIcon": "/Images/003.png", "ConsoleName": "Mega Drive", "MaxPossible": 20, "NumAwarded": 12, "NumAwardedHardcore": 12, "MostRecentAwardedDate": "2026-10-01T10:00:00+00:00", "HighestAwardKind": "beaten-hardcore"},
    {"GameID": 4, "Title": "Tetris", "ImageIcon": "/Images/004.png", "ConsoleName": "Game Boy", "MaxPossible": 10, "NumAwarded": 0, "NumAwardedHardcore": 0, "MostRecentAwardedDate": "", "HighestAwardKind": None}]}
state = {"mode": "ok", "calls": [], "summary": SUMMARY}
class Resp:
    def __init__(s, data): s.data = data
    def __enter__(s): return s
    def __exit__(s, *a): return False
    def read(s): return s.data if isinstance(s.data, bytes) else json.dumps(s.data).encode()
def server(req, timeout=None):
    url = req.full_url if hasattr(req, "full_url") else req
    state["calls"].append(url)
    if state["mode"] == "denied": raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)
    if state["mode"] == "offline": raise urllib.error.URLError("no network")
    if state["mode"] == "404": raise urllib.error.HTTPError(url, 404, "nf", {}, None)
    if "API_GetUserSummary" in url: return Resp(state["summary"])
    if "API_GetUserCompletionProgress" in url:
        if state["mode"] == "noprogress": raise urllib.error.HTTPError(url, 500, "boom", {}, None)
        return Resp(PROGRESS)
    return Resp(b"\x89PNG fake")

p = ra.fetch_profile("Xelnia", KEY, opener=server)
check("profile basics", p["user"] == "Xelnia" and p["rank"] == 4616 and p["points"] == 8317 and p["true_points"] == 26760)
check("the key and the user went to the server", any("y=" + KEY in c and "u=Xelnia" in c for c in state["calls"]), state["calls"][:1])
check("recent games carry their progress", [(g["title"], g["earned"], g["total"]) for g in p["recent_games"]] == [("Super Metroid", 25, 50), ("Crash Bandicoot", 40, 40)], p["recent_games"])
check("achievements newest first", [a["title"] for a in p["achievements"]] == ["Bombs", "Morph Ball"])
check("games newest first", [g["title"] for g in p["games"]][:3] == ["Super Metroid", "Crash Bandicoot", "Sonic"], [g["title"] for g in p["games"]])
check("totals", p["totals"] == {"games": 3, "earned": 77, "possible": 110, "mastered": 1, "completed": 0, "beaten": 1}, p["totals"])
check("image urls", ra.image_url("/Images/001.png") == "https://media.retroachievements.org/Images/001.png" and ra.image_url("00011").endswith("/Badge/00011.png"))
for mode, word in (("denied", "Web API key"), ("offline", "internet"), ("404", "doesn't know")):
    state["mode"] = mode
    try: ra.fetch_profile("Xelnia", KEY, opener=server); msg = ""
    except ra.RAError as e: msg = str(e)
    check(f"{mode}: friendly error", word in msg, msg)
state["mode"] = "noprogress"
p2 = ra.fetch_profile("Xelnia", KEY, opener=server)
check("progress list down: the profile still comes", p2["games"] == [] and p2["user"] == "Xelnia")
state["mode"] = "ok"
for bad in (("", KEY), ("Xelnia", "")):
    try: ra.fetch_profile(*bad, opener=server); msg = ""
    except ra.RAError as e: msg = str(e)
    check("missing input is explained", bool(msg), bad)
old = {"t": int(time.time()) - 3 * 86400, "points": 8200, "true_points": 26000, "earned": 70, "mastered": 0, "games": 2}
check("what's new", ra.changes_since(old, p) == "+117 points, +7 achievements, +1 game mastered, +1 new game", ra.changes_since(old, p))
check("nothing new / nothing to compare", ra.changes_since(ra.snapshot(p), p) == "" and ra.changes_since(None, p) == "")
check("ago()", ra.ago(30) == "just now" and ra.ago(3 * 86400) == "3 days ago" and ra.ago(3600) == "1 hour ago")
dl = ra.fetch_image("/Images/001.png", opener=server)
check("pictures are downloaded once and kept", dl and dl.is_file() and ra.fetch_image("/Images/001.png", opener=lambda *a, **k: (_ for _ in ()).throw(OSError())) == dl)
check("a failed picture is None, never an error", ra.fetch_image("/Images/zzz.png", opener=lambda *a, **k: (_ for _ in ()).throw(OSError())) is None)

# ---- the tab
from toolbox_app.tools import emutool as et
from PIL import Image
def fake_image(rel, opener=None):
    dest = ra.image_path(rel); dest.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (32, 32), "#c0392b").save(dest, "PNG"); return dest
et.EmuTool.ra_fetch = staticmethod(lambda u, k: ra.fetch_profile(u, k, opener=server))
et.EmuTool.ra_image = staticmethod(fake_image)
save_config({"keys_prompt_done": True, "settings": {"intro": False},
             "emutool": {"ra_snap": {"xelnia": old}}})
root = tk.Tk(); root.geometry("1200x950+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)
app.open_entry(next(e for e in app.all_tools() if e["name"] == "EmuTool")); pump(.5)
tool = app.tool; tab = tool.ra_tab
check("EmuTool now has a Games and a RetroAchievements tab", [t for t, _l in et.EmuTool.TABS] == ["games", "ra"] and tool.selected_tab_id() == "games")
check("the games side is still there", hasattr(tool, "grid_widget") and tool.grid_widget.winfo_exists())
tool.notebook.select(tab); pump(.3)
check("the RA tab shows the how-to when nothing is looked up", "Nothing looked up yet" in "".join(str(w.cget("text")) for w in tab.out.winfo_children()[0].winfo_children()[0].winfo_children()))
def texts(w=None):
    w = w or tab.out; out = []
    for c in w.winfo_children():
        if c.winfo_class() == "Label": out.append(str(c.cget("text")))
        out += texts(c)
    return out
# nothing typed
tab.lookup(); pump(.1)
check("no user: told what to do", "username" in tab.status.cget("text"))
tab.user_var.set("https://retroachievements.org/user/Xelnia"); tab.lookup(); pump(.1)
check("no key: told what to do", "key" in tab.status.cget("text").lower())
# denied
tab.key_var.set(KEY); state["mode"] = "denied"; tab.lookup(); pump(.6)
check("denied key: shown in red, nothing rendered", "Web API key" in tab.status.cget("text") and tab.profile is None)
state["mode"] = "ok"; tab.lookup(); pump(1.0)
all_text = " | ".join(texts())
check("the profile is shown", "Xelnia" in all_text and "Rank #4,616 of 45,654" in all_text and "8,317 points" in all_text and "26,760 retro points" in all_text, all_text[:300])
check("rich presence", "Fighting the boss" in all_text)
check("recent games with progress", "Super Metroid" in all_text and "25 / 50 (50%)" in all_text and "40 / 40 (100%)" in all_text)
check("mastered mark", "mastered" in all_text and "beaten" in all_text)
check("latest achievements", "Morph Ball" in all_text and "5 pts  (hardcore)" in all_text)
check("stats", "3" in all_text and "77 / 110" in all_text)
check("what's new since last time", "New since you last looked (3 days ago)" in all_text and "+117 points" in all_text, [t for t in texts() if "New since" in t])
check("saved: user, key, snapshot", load_config()["emutool"]["ra_user"] == "Xelnia" and load_config()["ra_api_key"] == KEY and load_config()["emutool"]["ra_snap"]["xelnia"]["points"] == 8317)
pump(.6)
shown_imgs = [l for lst in tab._labels.values() for l, px in lst if str(l.cget("image")) != str(tab._blank)]
check("pictures arrive and are shown", len(shown_imgs) >= 5, (len(shown_imgs), len(tab._labels)))
# a second lookup in the same session compares against the SAME baseline (the last session's)
SUMMARY2 = json.loads(json.dumps(SUMMARY)); SUMMARY2["TotalPoints"] = 8400; state["summary"] = SUMMARY2
tab.lookup(); pump(.8)
check("still compares with the previous session", "+200 points" in " | ".join(texts()) or "+200" in " | ".join(texts()), [t for t in texts() if "New since" in t])
# filter + show more
tab.filter_var.set("Mastered / completed"); tab._filter_changed(); pump(.3)
check("filter: only mastered", [g["title"] for g in tab.games_matching()] == ["Crash Bandicoot"])
tab.filter_var.set("In progress"); tab._filter_changed(); pump(.3)
check("filter: in progress", [g["title"] for g in tab.games_matching()] == ["Super Metroid", "Sonic"])
check("the choice is remembered", load_config()["emutool"]["ra_filter"] == "going")
# auto refresh
tab.AUTO_MS = 150; tab.auto_var.set(True); tab._auto_changed(); state["calls"].clear(); pump(1.2)
check("auto refresh fires", any("GetUserSummary" in c for c in state["calls"]), state["calls"])
tab.auto_var.set(False); tab._auto_changed()
# key hidden by default and can be shown
check("the key is hidden", tab.key_entry.cget("show") == "•"); tab._toggle_key(); check("and can be shown", tab.key_entry.cget("show") == "")
# the key is also listed in Settings > Your data, optional
# clear settings for EmuTool resets this tab's memory but keeps the key
from toolbox_app.registry import settings_keys
check("Clear settings for EmuTool covers this tab but not the key", "emutool" in settings_keys({"name": "EmuTool"}) and "ra_api_key" not in settings_keys({"name": "EmuTool"}))
# opening a fresh tab with saved info looks it up by itself on first visit
app.show_menu(); pump(.5)
app.drop_all_kept() if hasattr(app, "drop_all_kept") else None
state["calls"].clear()
app.open_entry(next(e for e in app.all_tools() if e["name"] == "EmuTool")); pump(.5)
check("nothing is requested just by opening EmuTool", not state["calls"], state["calls"])
app.tool.notebook.select(app.tool.ra_tab); pump(1.2)
check("opening the RA tab with saved details looks it up", app.tool.ra_tab.profile is not None and state["calls"])
root.destroy()
print("ALL OK" if not fails else f"{len(fails)} FAILURE(S): {fails}")
