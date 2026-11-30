import os, sys, tempfile, time, json, html, random, collections
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks, steam_pick as sp
from toolbox_app.core import load_config, save_config
from toolbox_app.registry import TOOLS
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
ks.check_async = lambda *a, **k: None


# ------------------------------------------------------------ the tab, with a stand-in for Steam
from PIL import Image
import io
def jpg(color):
    b = io.BytesIO(); Image.new("RGB", (460, 215), color).save(b, "JPEG"); return b.getvalue()
class FakeSteam:
    def __init__(self):
        self.calls = collections.Counter(); self.played = {}; self.appids = list(range(100, 130)); self.no_image = set(); self.fail = None
        self.ach = {}; self.wish_error = None
    def resolve(self, text):
        self.calls["resolve"] += 1
        if text == "nobody": raise ValueError('No Steam profile found for "nobody".')
        return "76561198000000000"
    def wishlist(self, sid):
        self.calls["wishlist"] += 1
        return [] if self.wish_error else list(self.appids)
    def owned(self, sid):
        self.calls["owned"] += 1; return self.played
    def details(self, appid, cc):
        self.calls["details"] += 1
        return {"name": f"Game {appid}", "release_date": {"date": "3 Mar, 2021"}, "genres": [{"description": "Action"}, {"description": "Indie"}],
                "price_overview": {"final_formatted": "€9,99", "discount_percent": 50}, "is_free": False}
    def achievements(self, sid, appid):
        self.calls["ach"] += 1; return self.ach.get(appid, (4, 10))
    def image(self, appid):
        return None if appid in self.no_image else jpg((appid * 7 % 255, 90, 160))
fake = FakeSteam()
from toolbox_app.tools import steam_picker as spk
spk.PickPanel.source_factory = staticmethod(lambda: fake)
spk.ANIM_MS = 700; spk.REVEAL_MS = 30
messagebox.showwarning = lambda *a, **k: None
root = tk.Tk(); root.geometry("1000x900+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
def until(cond, limit=15):
    end = time.time() + limit
    while time.time() < end:
        root.update(); time.sleep(.02)
        if cond(): return True
    return False
pump(.5)
e = [t for t in TOOLS if t["name"] == "Steam VS Keys"][0]
app.open_entry(e); pump(.6); t = app.tool; P = t.picker
check("the tool has two tabs, prices first", [t.nb.tab(i, "text") for i in range(2)] == ["Wishlist prices", "Random pick"])
check("the old prices tab is still there", hasattr(t, "tree") and t.go_btn.winfo_exists())
t.nb.select(t.pick_tab); pump(.3)
opened_urls = []
spk.PickPanel.steam_opener = staticmethod(lambda url: opened_urls.append(url))
t.steam_var.set("predmarble")
P.source_var.set("My wishlist"); P.source_changed()
check("new buttons start disabled", all(str(b.cget("state")) == "disabled" for b in (P.library_btn, P.launch_btn)))
check("exclude-free is off by default", not P.free_var.get() and load_config().get("steampick", {}).get("exclude_free") in (None, False))
P.start(); until(lambda: P.result is not None and not P.reel.spinning and P.busy is False, 15); pump(.5)
w = P.result["winner"]
check("wishlist game: open-in-library works, launch is off (you don't own it)", str(P.library_btn.cget("state")) == "normal" and str(P.launch_btn.cget("state")) == "disabled")
P.library_btn.invoke()
check("an unowned game opens its store page inside the Steam app (steam://, not the browser)", opened_urls == [f"steam://store/{w}"], opened_urls)
P.launch_btn.invoke() if str(P.launch_btn.cget("state")) == "normal" else None
check("launch does nothing for a game you don't own", opened_urls == [f"steam://store/{w}"])
# library game, owned
opened_urls.clear()
fake.appids = [700]; fake.played = {700: {"hours": 3.0, "last": 1, "name": "Mine"}}
P.source_var.set("My library"); P.source_changed(); P.reload(); until(lambda: P.result is not None and P.result["winner"] == 700 and not P.reel.spinning and P.busy is False, 15); pump(.5)
check("owned game: both buttons on", str(P.library_btn.cget("state")) == "normal" and str(P.launch_btn.cget("state")) == "normal")
P.library_btn.invoke()
check("open in library -> steam://nav/games/details/<id>", opened_urls[-1] == "steam://nav/games/details/700", opened_urls)
check("status says so", "library" in P.status.cget("text"), P.status.cget("text"))
P.launch_btn.invoke()
check("launch -> steam://rungameid/<id>", opened_urls[-1] == "steam://rungameid/700", opened_urls)
def boom(url): raise OSError("no handler")
spk.PickPanel.steam_opener = staticmethod(boom)
P.launch_btn.invoke()
check("Steam missing: a friendly message, no crash", "Steam" in P.status.cget("text") and "installed" in P.status.cget("text"), P.status.cget("text"))
spk.PickPanel.steam_opener = staticmethod(lambda url: opened_urls.append(url))
check("the browser button still works separately", str(P.open_btn.cget("state")) == "normal")
# wishlist game that IS in the library list counts as owned
P.source_var.set("My wishlist"); P.source_changed()
fake.appids = [701]; fake.played = {701: {"hours": 0, "last": 0, "name": "Owned wish"}}
P.reload(); until(lambda: P.result is not None and P.result["winner"] == 701 and not P.reel.spinning and P.busy is False, 15); pump(.5)
check("a wishlist game that you also own can be launched", str(P.launch_btn.cget("state")) == "normal")
P._clear_result()
check("clearing the result disables them again", str(P.library_btn.cget("state")) == "disabled" and str(P.launch_btn.cget("state")) == "disabled")

# ---- exclude free games
free_ids = {800, 801, 802, 803}
orig_details = fake.details
def details(appid, cc):
    d = orig_details(appid, cc); d["is_free"] = appid in free_ids
    if appid in free_ids: d.pop("price_overview", None)
    return d
fake.details = details
fake.appids = [800, 801, 802, 803, 804]; fake.played = {}
P.source_var.set("My wishlist"); P.source_changed()
P.free_var.set(True); P._save_options(); P.cache = None
check("option is saved", load_config()["steampick"]["exclude_free"] is True)
wins = collections.Counter(); 
for _ in range(6):
    P.last_pick = None; P.start(); until(lambda: P.busy is False and P.result is not None and not P.reel.spinning, 20); wins[P.result["winner"]] += 1
check("only the paid game is ever picked", set(wins) == {804}, dict(wins))
check("the status says free games were left out", "free games left out" in P.status.cget("text"), P.status.cget("text"))
check("free games found are remembered (so later picks skip them without asking)", {800, 801, 802, 803} & P.known_free and len(P.known_free) >= 1)
n0 = fake.calls["details"]; P.last_pick = None; P.start(); until(lambda: P.busy is False and not P.reel.spinning, 20)
check("later picks only ask the store about the winner (plus the card), not the free ones again", fake.calls["details"] - n0 <= 2, fake.calls["details"] - n0)
P.free_var.set(False); P._save_options()
wins = collections.Counter()
for _ in range(25):
    P.last_pick = None; P.start(); until(lambda: P.busy is False and P.result is not None and not P.reel.spinning, 20); wins[P.result["winner"]] += 1
check("with it off, free games come up again", len(set(wins) & free_ids) >= 1, dict(wins))
# everything free
fake.appids = [800, 801]; P.cache = None; P.known_free.clear(); P.free_var.set(True); P._save_options()
P.last_pick = None; P.start(); until(lambda: P.busy is False, 20); pump(.3)
check("all free: explained, not stuck", "free to play" in P.status.cget("text") and not P.busy, P.status.cget("text"))
# a store page that can't be read doesn't block
fake.details = lambda appid, cc: None
fake.appids = [900]; P.cache = None
P.start(); until(lambda: P.busy is False and P.result is not None and not P.reel.spinning, 20)
check("unreadable store page: the game is kept, not dropped", P.result["winner"] == 900)
root.destroy()
print("FAILS:", fails); sys.exit(1 if fails else 0)
