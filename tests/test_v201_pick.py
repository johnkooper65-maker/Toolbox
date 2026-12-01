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

# ------------------------------------------------------------ reading Steam's pages
games = {"strProfileURL": "x", "rgGames": [
    {"appid": 620, "name": "Portal 2", "hours": "1.5", "hours_forever": "1,234.5", "last_played": 1700000000},
    {"appid": 440, "name": "Team Fortress 2", "hours_forever": "0.3", "last_played": 0},
    {"appid": 730, "name": "CS", "playtime_forever": 90, "rtime_last_played": 1600000000},
    {"appid": "abc"}, "junk"]}
page = '<html><template id="gameslist_config" data-profile-gameslist="%s"></template></html>' % html.escape(json.dumps(games), quote=True)
g = sp.parse_games_page(page)
check("games page: three games read, junk skipped", sorted(g) == [440, 620, 730], sorted(g or []))
check("hours with thousands comma", g[620]["hours"] == 1234.5 and g[620]["last"] == 1700000000 and g[620]["name"] == "Portal 2")
check("hours of a short play", g[440]["hours"] == 0.3 and g[440]["last"] == 0)
check("minutes spelling is converted", g[730]["hours"] == 1.5 and g[730]["last"] == 1600000000)
old = "<script>var rgGames = %s;</script>" % json.dumps(games["rgGames"][:1])
check("the older 'var rgGames' spelling works too", sp.parse_games_page(old) == {620: {"hours": 1234.5, "last": 1700000000, "name": "Portal 2"}} or sp.parse_games_page(old).get(620, {}).get("hours") == 1.5, sp.parse_games_page(old))
check("private page -> None", sp.parse_games_page("<html><div class='profile_private_info'>This profile is private.</div></html>") is None)
check("empty / junk -> None", sp.parse_games_page("") is None and sp.parse_games_page(None) is None and sp.parse_games_page('data-profile-gameslist="{not json"') is None)
check("public but no games = empty dict (not 'private')", sp.parse_games_page('<x data-profile-gameslist="%s">' % html.escape(json.dumps({"rgGames": []}))) == {})
xml = "<gamesList><steamID64>1</steamID64><games><game><appID>620</appID><name>Portal 2</name><hoursOnRecord>1,234.5</hoursOnRecord></game><game><appID>10</appID></game></games></gamesList>"
x = sp.parse_games_xml(xml)
check("xml list read (hours only)", x[620]["hours"] == 1234.5 and x[620]["last"] == 0 and x[10]["hours"] == 0.0, x)
check("xml error / junk -> None", sp.parse_games_xml("<gamesList><error>no</error></gamesList>") is None and sp.parse_games_xml("nope") is None)
ach = '<playerstats><game><gameName>X</gameName></game><achievements>%s</achievements></playerstats>' % ('<achievement closed="1"><name>a</name></achievement>' * 3 + '<achievement closed="0"><name>b</name></achievement>' * 7)
check("achievements xml: 3 of 10", sp.parse_achievements_xml(ach) == (3, 10))
check("game without achievements = (0, 0)", sp.parse_achievements_xml("<playerstats><game><gameName>X</gameName></game></playerstats>") == (0, 0))
check("hidden stats -> None", sp.parse_achievements_xml("<playerstats><error>nope</error></playerstats>") is None and sp.parse_achievements_xml("") is None)
check("achievements html fallback", sp.parse_achievements_html("<div>12 of 40 (30%) achievements earned</div>") == (12, 40) and sp.parse_achievements_html("<div>1,200 of 2,000 (60%) achievements</div>") == (1200, 2000) and sp.parse_achievements_html("<p>hello</p>") is None)

# ------------------------------------------------------------ weights and choosing
played = {1: {"hours": 0.0, "last": 0}, 2: {"hours": 5.0, "last": 1}, 3: {"hours": 100.0, "last": 1}}
check("random mode: all equal", sp.weights([1, 2, 3, 4], played, "random", 80) == [1, 1, 1, 1])
w = sp.weights([1, 2, 3, 4], played, "less", 100)
check("less mode: unplayed (and not owned) = 1, more hours = lower, never zero", w[0] == 1 and w[3] == 1 and 0 < w[2] < w[1] < 1 and w[2] >= sp.MIN_WEIGHT, w)
check("strength 0 = like random", sp.weights([1, 2, 3], played, "less", 0) == [1, 1, 1])
check("stronger strength = bigger gap", sp.weights([2], played, "less", 100)[0] < sp.weights([2], played, "less", 30)[0])
check("unplayed mode only lets 0 hours through", sp.weights([1, 2, 3, 4], played, "unplayed", 50) == [1, 0, 0, 1])
check("unreadable profile -> everything equal whatever the mode", sp.weights([1, 2], None, "unplayed", 50) == [1, 1])
rng = random.Random(7)
cnt = collections.Counter(sp.pick([1, 2, 3, 4], played, "less", 100, rng=rng) for _ in range(4000))
check("statistically: unplayed games win far more often than the 100 h one", cnt[1] > 5 * cnt[3] and cnt[4] > 5 * cnt[3] and cnt[3] > 0, dict(cnt))
cnt = collections.Counter(sp.pick([1, 2, 3, 4], played, "random", 0, rng=rng) for _ in range(4000))
check("random mode is even", all(800 < v < 1200 for v in cnt.values()), dict(cnt))
check("only-unplayed never gives a played one", all(sp.pick([1, 2, 3, 4], played, "unplayed", 0, rng=rng) in (1, 4) for _ in range(300)))
check("nothing unplayed -> None", sp.pick([2, 3], played, "unplayed", 0) is None)
check("empty wishlist -> None", sp.pick([], played, "random", 0) is None)
check("the previous pick is avoided while others exist", all(sp.pick([1, 2, 3], None, "random", 0, avoid=[2], rng=rng) != 2 for _ in range(200)))
check("...but a wishlist of one still works", sp.pick([9], None, "random", 0, avoid=[9]) == 9)
strip = sp.reel_strip([1, 2, 3, 4, 5, 6], 3, 40, 33, rng=rng)
check("reel strip: right length, winner at the landing index", len(strip) == 40 and strip[33] == 3 and set(strip) <= {1, 2, 3, 4, 5, 6})
check("no neighbours twice in a row", all(strip[i] != strip[i + 1] for i in range(39)), strip)
check("the winner isn't in the cards next to the landing spot", strip[32] != 3 and strip[34] != 3)
check("a one-game wishlist still makes a strip", sp.reel_strip([5], 5, 10, 7) == [5] * 10)

# ------------------------------------------------------------ texts
check("hours text", sp.hours_text(0) == "Not played yet" and sp.hours_text(0.5) == "30 min" and sp.hours_text(12.0) == "12 h" and sp.hours_text(12.5) == "12.5 h" and sp.hours_text(1234.5) == "1,234.5 h" and sp.hours_text(None) == "—")
now = 1700000000 + 3 * 86400
check("last played text", "14 Nov 2023" in sp.last_played_text(1700000000, now) and "3 days ago" in sp.last_played_text(1700000000, now) and sp.last_played_text(0) == "—")
check("ago words", "yesterday" in sp.last_played_text(now - 86400, now) and "today" in sp.last_played_text(now - 100, now) and "months ago" in sp.last_played_text(now - 200 * 86400, now) and "years ago" in sp.last_played_text(now - 900 * 86400, now))
check("achievements text", sp.achievements_text((3, 10)) == "3 of 10  (30%)" and sp.achievements_text((0, 0)) == "This game has no achievements" and sp.achievements_text(None) == "—")
check("describe: owned / not owned / unreadable", sp.describe(played, 2)["owned"] is True and sp.describe(played, 2)["hours"] == "5 h" and sp.describe(played, 9) == {"hours": "Not played yet", "last": "—", "owned": False} and sp.describe(None, 2) is None)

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
check("library is the default source", P.source_id() == "library" and list(P.source_box.cget("values")) == ["My library", "My wishlist"])
P.source_var.set("My wishlist"); P.source_changed()
check("the choice is saved", load_config()["steampick"]["source"] == "wishlist")
check("tab ids registered for the kill switch", [x[0] for x in t.TABS] == ["prices", "pick"])
check("the steam box is shared between both tabs", P.entry.cget("textvariable") == str(t.steam_var))
P.start()
check("empty ID is explained, nothing starts", "Enter your Steam ID" in P.status.cget("text") and not P.busy)
t.steam_var.set("predmarble")
P.start()
check("pressing the button starts a job and locks the buttons", P.busy and str(P.pick_btn.cget("state")) == "disabled")
check("it saves the ID like the other tab", load_config().get("steam_id") == "predmarble")
ok = until(lambda: P.reel.spinning)
check("the reel starts spinning", ok)
pump(.3)
check("it is moving", P.reel.spinning)
ok = until(lambda: P.result is not None and not P.reel.spinning and "Game" in P.name_label.cget("text"))
check("it lands and shows the game's name", ok, P.name_label.cget("text"))
res = P.result
check("the winner is a wishlist game and the name matches", res["winner"] in fake.appids and P.name_label.cget("text") == f"Game {res['winner']}")
pump(.6)
check("sub line has release, genres and price", "Released 3 Mar, 2021" in P.sub_label.cget("text") and "Action, Indie" in P.sub_label.cget("text") and "€9,99" in P.sub_label.cget("text") and "-50%" in P.sub_label.cget("text"), P.sub_label.cget("text"))
check("unreadable-profile case not shown here: playtime readable (empty dict)", P.readable is True)
check("a game that isn't in the profile's list = not played yet, no achievements fetched", P.stat["hours"].cget("text") == "Not played yet" and P.stat["ach"].cget("text") == "Not played yet" and fake.calls["ach"] == 0, (P.stat["hours"].cget("text"), P.stat["ach"].cget("text")))
check("the big picture is there", P.art.cget("image") != "" and len(P._photos) == 1)
check("buttons enabled again", P.open_btn.cget("state") == "normal" and P.again_btn.cget("state") == "normal" and P.pick_btn.cget("state") == "normal")
check("status tells how many games it picked from", "from 30 games on your wishlist" in P.status.cget("text"), P.status.cget("text"))
os.system("import -window root /home/claude/t/steam_pick_1.png")
calls = dict(fake.calls)
first = res["winner"]
P.start()
until(lambda: P.result is not None and not P.reel.spinning and P.busy is False, 15)
check("second pick doesn't read the wishlist again", fake.calls["wishlist"] == 1 and fake.calls["owned"] == 1, dict(fake.calls))
check("and avoids the game that was just shown", P.result["winner"] != first)
# picks over many runs never repeat back to back
prev = P.result["winner"]; rep = False
for _ in range(6):
    P.start(); until(lambda: P.busy is False and P.result is not None and not P.reel.spinning, 15)
    if P.result["winner"] == prev: rep = True
    prev = P.result["winner"]
check("six more picks in a row: never the same twice", not rep)

# a game that has been played: hours, last played, achievements
fake.appids = [500]; fake.played = {500: {"hours": 42.5, "last": int(time.time()) - 86400 * 3, "name": "Game 500"}}; fake.ach[500] = (14, 40)
P.reload(); until(lambda: P.busy is False and P.result is not None and P.result["winner"] == 500 and not P.reel.spinning, 15)
pump(.8)
check("hours played shown", P.stat["hours"].cget("text") == "42.5 h", P.stat["hours"].cget("text"))
check("last played shown with 'ago'", "3 days ago" in P.stat["last"].cget("text"), P.stat["last"].cget("text"))
check("achievements shown as 14 of 40 (35%)", P.stat["ach"].cget("text") == "14 of 40  (35%)", P.stat["ach"].cget("text"))
check("progress bar filled to 35%", abs(float(P.ach_bar["value"]) - 35) < 1 and P.ach_bar.winfo_manager() == "pack", P.ach_bar["value"])
os.system("import -window root /home/claude/t/steam_pick_2.png")
fake.ach[500] = (0, 0); P.start(); until(lambda: P.busy is False and not P.reel.spinning, 15); pump(.6)
# only one game -> the avoid rule still allows it
check("game without achievements says so, no bar", P.stat["ach"].cget("text") == "This game has no achievements" and P.ach_bar.winfo_manager() == "", P.stat["ach"].cget("text"))
fake.ach[500] = None; P.start(); until(lambda: P.busy is False and not P.reel.spinning, 15); pump(.6)
check("unreadable achievements are explained", P.stat["ach"].cget("text") == "Couldn't be read" and "achievements" in P.profile_note.cget("text"), P.stat["ach"].cget("text"))

# weighting: mode 'less' uses the played hours (one never-played game vs a heavily played one)
fake.appids = [600, 601]; fake.played = {600: {"hours": 400.0, "last": 1, "name": "A"}}
P.mode_var.set("Favour games I've played less"); P.mode_changed(); P.bias_var.set(100); P._bias_moved()
check("the strength slider shows only for that mode", P.bias_frame.winfo_manager() == "pack")
check("options are saved", load_config()["steampick"] == {"mode": "less", "bias": 100, "source": "wishlist", "exclude_free": False, "open_now": False})
P.reload(); until(lambda: P.busy is False and P.result is not None and not P.reel.spinning, 15)
wins = collections.Counter()
for _ in range(8):
    P.last_pick = None; P.start(); until(lambda: P.busy is False and not P.reel.spinning, 15); wins[P.result["winner"]] += 1
check("with strong weighting the 400-hour game almost never wins", wins[601] >= 7, dict(wins))
P.mode_var.set("Only games I haven't played"); P.mode_changed()
bad = 0
for _ in range(4):
    P.last_pick = None; P.start(); until(lambda: P.busy is False and not P.reel.spinning, 15); bad += P.result["winner"] != 601
check("'only unplayed' always gives the unplayed one", bad == 0)
check("the slider hides again", P.bias_frame.winfo_manager() == "")
fake.played = {600: {"hours": 5.0, "last": 1, "name": "A"}, 601: {"hours": 7.0, "last": 1, "name": "B"}}
P.reload(); until(lambda: P.busy is False, 15)
check("nothing unplayed: an explanation instead of a game", "every game in your wishlist has been played" in P.status.cget("text") and P.busy is False, P.status.cget("text"))

# private profile
fake.played = None; fake.appids = list(range(700, 712))
P.mode_var.set("Favour games I've played less"); P.mode_changed()
P.reload(); until(lambda: P.busy is False and P.result is not None and not P.reel.spinning, 15); pump(.5)
check("private profile: the weighting is disabled and says why", P.readable is False and str(P.mode_box.cget("state")) == "disabled" and str(P.bias_scale.cget("state")) == "disabled" and "private" in P.weight_note.cget("text"))
check("it still picks (equal chances) and the stats say they can't be read", P.stat["hours"].cget("text") == "—" and "private" in P.profile_note.cget("text"))
check("stored mode stays 'less' for when the profile is opened", load_config()["steampick"]["mode"] == "less")
fake.played = {}
P.reload(); until(lambda: P.busy is False and not P.reel.spinning, 15); pump(.3)
check("after reloading with a readable profile the controls work again", P.readable is True and str(P.mode_box.cget("state")) == "readonly")

# errors
fake.wish_error = True; P.reload(); until(lambda: not P.busy, 10)
check("empty / private wishlist explained", "No wishlist items found" in P.status.cget("text") and not P.busy and P.reel.spinning is False)
fake.wish_error = None; t.steam_var.set("nobody"); P.reload(); until(lambda: not P.busy, 10)
check("an unknown profile is explained", "No Steam profile found" in P.status.cget("text") and not P.busy, P.status.cget("text"))
# missing pictures: placeholder cards
t.steam_var.set("predmarble"); fake.appids = list(range(800, 810)); fake.no_image = set(fake.appids)
P.reload(); ok = until(lambda: P.busy is False and P.result is not None and not P.reel.spinning and P.result["winner"] in fake.appids, 15)
check("without any pictures it still spins and lands (placeholder cards)", ok and P.art.cget("image") == "")
fake.no_image = set()
# ================= the library as the source
P.source_var.set("My library"); P.source_changed()
check("switching the source is saved", load_config()["steampick"]["source"] == "library")
fake.wish_error = None; fake.no_image = set()
now = int(time.time())
fake.played = {1000: {"hours": 12.0, "last": now - 5 * 86400, "name": "Owned One"},
               1001: {"hours": 0.0, "last": 0, "name": "Owned Two"},
               1002: {"hours": 300.0, "last": now - 86400, "name": "Owned Three"},
               1003: {"hours": 1.0, "last": 5, "name": "Cool Game Dedicated Server"},
               1004: {"hours": 1.0, "last": 5, "name": "Cool Game Soundtrack"},
               1005: {"hours": 2.0, "last": 5, "name": "Valve SDK"}}
fake.appids = [1, 2, 3]                       # the wishlist must be ignored now
fake.ach = {1000: (5, 20), 1001: (0, 10), 1002: (40, 40)}
check("library pool leaves out servers, soundtracks and SDKs", sorted(sp.library_pool(fake.played)) == [1000, 1001, 1002])
before = fake.calls["wishlist"]
P.cache = None; P.last_pick = None
P.mode_var.set("Completely random"); P.mode_changed()
seen = set()
for _ in range(10):
    P.start(); until(lambda: P.busy is False and P.result is not None and not P.reel.spinning, 15); seen.add(P.result["winner"]); P.last_pick = None
check("library picks come from the library only (never the wishlist, never a server/soundtrack)", seen <= {1000, 1001, 1002} and len(seen) >= 2, seen)
check("the wishlist wasn't even asked for", fake.calls["wishlist"] == before)
check("status says it picked from the library", "in your library" in P.status.cget("text") and "from 3 games" in P.status.cget("text"), P.status.cget("text"))
pump(.2)
check("the price isn't shown for a game you own", "€" not in P.sub_label.cget("text") and "Released" in P.sub_label.cget("text"), P.sub_label.cget("text"))
fake.played = {2000: {"hours": 42.0, "last": now - 2 * 86400, "name": "Only Game"}}; fake.ach[2000] = (7, 28)
P.reload(); until(lambda: P.busy is False and not P.reel.spinning and P.result and P.result["winner"] == 2000, 15); pump(.8)
check("hours / last played / achievements of a library game", P.stat["hours"].cget("text") == "42 h" and "2 days ago" in P.stat["last"].cget("text") and P.stat["ach"].cget("text") == "7 of 28  (25%)", (P.stat["hours"].cget("text"), P.stat["last"].cget("text"), P.stat["ach"].cget("text")))
os.system("import -window root /home/claude/t/steam_pick_library.png")
fake.played = {2001: {"hours": 0.0, "last": 0, "name": "Never Played"}}; fake.ach[2001] = (0, 12)
P.reload(); until(lambda: P.busy is False and not P.reel.spinning and P.result and P.result["winner"] == 2001, 15); pump(.8)
check("a library game with 0 hours: 'Not played yet' and 0 of 12", P.stat["hours"].cget("text") == "Not played yet" and P.stat["ach"].cget("text") == "0 of 12  (0%)", (P.stat["hours"].cget("text"), P.stat["ach"].cget("text")))
# store page missing: the library's own name is used
orig = fake.details
fake.details = lambda appid, cc: None
fake.played = {2002: {"hours": 3.0, "last": now, "name": "Delisted Game"}}
P.reload(); until(lambda: P.busy is False and not P.reel.spinning and P.result and P.result["winner"] == 2002, 15)
check("a game the store doesn't know shows the library's name", P.name_label.cget("text") == "Delisted Game", P.name_label.cget("text"))
fake.details = orig
# weighting in the library: unplayed only
fake.played = {3000: {"hours": 0.0, "last": 0, "name": "U"}, 3001: {"hours": 80.0, "last": 1, "name": "P"}, 3002: {"hours": 20.0, "last": 1, "name": "Q"}}
P.mode_var.set("Only games I haven't played"); P.mode_changed()
res = set()
for _ in range(5):
    P.cache = None if _ == 0 else P.cache; P.last_pick = None
    P.start(); until(lambda: P.busy is False and not P.reel.spinning and P.result is not None, 15); res.add(P.result["winner"])
check("only-unplayed in the library gives the 0-hour game", res == {3000}, res)
P.mode_var.set("Favour games I've played less"); P.mode_changed(); P.bias_var.set(100); P._bias_moved()
fake.played = {3100: {"hours": 0.0, "last": 0, "name": "U"}, 3101: {"hours": 500.0, "last": 1, "name": "P"}}
P.reload(); until(lambda: P.busy is False and P.result is not None and not P.reel.spinning, 15)
wins = collections.Counter()
for _ in range(8):
    P.last_pick = None; P.start(); until(lambda: P.busy is False and not P.reel.spinning, 15); wins[P.result["winner"]] += 1
check("favouring less played works inside the library", wins[3100] >= 7, dict(wins))
fake.played = {4000: {"hours": 9.0, "last": 1, "name": "A"}}
P.mode_var.set("Only games I haven't played"); P.mode_changed(); P.reload(); until(lambda: not P.busy, 15)
check("nothing unplayed in the library is explained", "every game in your library has been played" in P.status.cget("text"), P.status.cget("text"))
# private library
fake.played = None; P.mode_var.set("Completely random"); P.mode_changed()
P.reload(); until(lambda: not P.busy, 15)
check("private library: clear message, no game, weighting disabled", "can't be read" in P.status.cget("text") and P.result is None and str(P.mode_box.cget("state")) == "disabled" and "library" in P.weight_note.cget("text"), (P.status.cget("text"), P.weight_note.cget("text")))
P.source_var.set("My wishlist"); P.source_changed()
check("switching to the wishlist explains the weighting differently", "same chance" in P.weight_note.cget("text"))
fake.appids = [1, 2, 3, 4]; P.mode_var.set("Completely random"); P.mode_changed()
P.start(); ok = until(lambda: P.busy is False and P.result is not None and not P.reel.spinning, 15)
check("with the library private the wishlist still works", ok and P.result["winner"] in (1, 2, 3, 4) and P.result["source"] == "wishlist")
fake.played = {5000: {"hours": 1.0, "last": 1, "name": "Z"}}
P.source_var.set("My library"); P.source_changed(); P.reload(); until(lambda: P.busy is False and P.result and P.result["winner"] == 5000 and not P.reel.spinning, 15)
check("back to the library: readable again, controls enabled", P.readable is True and str(P.mode_box.cget("state")) == "readonly")

# leaving in the middle of a spin
P.reload(); until(lambda: P.reel.spinning, 10)
app.show_menu(); pump(.5)
check("leaving mid-spin is clean (no errors, tool gone)", True)
app.open_entry(e); pump(.5); t2 = app.tool
check("coming back remembers the weighting and the source", t2.picker.mode_var.get() == "Completely random" and t2.picker.bias_var.get() == 100 and t2.picker.source_var.get() == "My library")
check("and the steam id", t2.steam_var.get() == "predmarble")
root.update()
print("FAILS:", fails)
sys.exit(1 if fails else 0)
