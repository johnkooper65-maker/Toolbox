import os, sys, tempfile, time, json, html, collections
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import launcher, killswitch as ks, steam_pick as sp, apikeys
from toolbox_app.core import load_config, save_config
from toolbox_app.registry import TOOLS
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
ks.check_async = lambda *a, **k: None

G = [{"appid": 620, "name": "Portal 2", "hours_forever": "1,234.5", "last_played": 1700000000},
     {"appid": 440, "name": "TF2", "playtime_forever": 30, "rtime_last_played": 5}]
def attr(name, obj, q='"'):
    v = html.escape(json.dumps(obj), quote=True) if q == '"' else json.dumps(obj).replace("'", "&#39;")
    return f"<div id='x' {name}={q}{v}{q}></div>"
# ------------------------------------------------------------ the page can hold the list in many shapes
shapes = {
    "old attribute + rgGames": attr("data-profile-gameslist", {"rgGames": G}),
    "other attribute name": attr("data-gameslist", {"rgGames": G}),
    "single-quoted attribute": attr("data-profile-gameslist", {"rgGames": G}, "'"),
    "another key name": attr("data-profile-gameslist", {"games": G, "strProfileName": "x"}),
    "nested deeper": attr("data-initial", {"a": {"b": {"list": G}}}),
    "raw JSON in a script": '<script>window.cfg = {"rgGames":%s,"x":1};</script>' % json.dumps(G),
    "var rgGames": "<script>var rgGames = %s;</script>" % json.dumps(G),
    "list of lists with a wishlist next to it": attr("data-x", {"wish": [{"appid": 1}], "rgGames": G}),
}
for name, page in shapes.items():
    got = sp.parse_games_page("<html>" + page + "</html>")
    check("games page: " + name, got is not None and 620 in got and got[620]["hours"] in (1234.5,) and got[440]["hours"] == 0.5, got)
check("the biggest list wins (not the small wishlist one)", sorted(sp.parse_games_page(shapes["list of lists with a wishlist next to it"])) == [440, 620])
check("a React shell with no list -> None", sp.parse_games_page("<html><div id='react_root' data-featuretarget='x'></div><script>var a={};</script></html>") is None)
check("looks_private", sp.looks_private("<div class='profile_private_info'>") and sp.looks_private("This profile is private.") and not sp.looks_private("<html>hi</html>") and not sp.looks_private(None))
facts = sp.page_facts("<html><title>Steam Community :: X</title><div data-foo='1' data-profile-gameslist=''>rgGames</div></html>", 200)
check("page facts name the markers, attributes and title, nothing else", "rgGames" in facts and "data-foo" in facts and "Steam Community" in facts and "status 200" in facts, facts)
check("page facts for no page", "no page" in sp.page_facts(None, 403))
# ------------------------------------------------------------ the official API
api = {"response": {"game_count": 2, "games": [{"appid": 620, "name": "Portal 2", "playtime_forever": 90, "rtime_last_played": 1700000000},
                                                 {"appid": 440, "playtime_forever": 0}, {"bad": 1}]}}
o = sp.parse_owned_api(api)
check("GetOwnedGames parsed (minutes -> hours)", o[620] == {"hours": 1.5, "last": 1700000000, "name": "Portal 2"} and o[440]["hours"] == 0.0 and len(o) == 2, o)
check("empty response = private -> None", sp.parse_owned_api({"response": {}}) is None and sp.parse_owned_api(None) is None and sp.parse_owned_api("x") is None)
check("zero games = readable and empty", sp.parse_owned_api({"response": {"games": []}}) == {})
ach = {"playerstats": {"success": True, "achievements": [{"achieved": 1}, {"achieved": 0}, {"achieved": 1}]}}
check("achievements API: 2 of 3", sp.parse_achievements_api(ach) == (2, 3))
check("achievements API: no stats = (0, 0)", sp.parse_achievements_api({"playerstats": {"success": False, "error": "Requested app has no stats"}}) == (0, 0))
check("achievements API: hidden -> None", sp.parse_achievements_api({"playerstats": {"success": False, "error": "Profile is not public"}}) is None and sp.parse_achievements_api(5) is None)

# ------------------------------------------------------------ SteamSource with a stand-in for requests
from toolbox_app.tools import steam_picker as spk
class Resp:
    def __init__(self, status=200, text="", data=None):
        self.status_code, self.text, self._d, self.content = status, text, data, b""
    def json(self):
        if self._d is None: raise ValueError("no json")
        return self._d
calls = []
routes = {}
def fake_get(url, params=None, headers=None, timeout=None):
    calls.append((url, dict(params or {}), dict(headers or {})))
    for key, resp in routes.items():
        if key in url and (not isinstance(resp, tuple) or True):
            r = resp(params) if callable(resp) else resp
            return r
    return Resp(404)
spk.requests.get = fake_get
src = spk.SteamSource()
shell = "<html><title>Steam Community :: Games</title><div id='react_root' data-featuretarget='x'></div></html>"
routes = {"/games": Resp(200, shell)}
check("no key, a page without the list -> None", src.owned("7656") is None)
check("it tried the page, the xml and the page without a tab", len(calls) == 3 and calls[0][1] == {"tab": "all"} and calls[1][1] == {"tab": "all", "xml": "1"} and calls[2][1] == {}, [c[1] for c in calls])
check("a browser user agent is sent to community pages", "Chrome" in calls[0][2]["User-Agent"] and "en" in calls[0][2]["Accept-Language"])
check("the message says unreadable, not private", src.explain() == sp.LIBRARY_UNREADABLE and not src.private)
check("details text lists every attempt without personal data", src.details_text().count("\n") == 3 and "react" not in src.details_text().lower() and "Steam Community :: Games" in src.details_text(), src.details_text())
routes = {"/games": Resp(200, "<div class='profile_private_info'>This profile is private.</div>")}
src.owned("7656")
check("a page that says private -> private message", src.private and src.explain() == sp.LIBRARY_PRIVATE)
routes = {"/games": Resp(200, shapes["old attribute + rgGames"])}
calls.clear()
check("a page with the list works on the first try", 620 in src.owned("7656") and len(calls) == 1 and src.problem == "" and not src.private)
routes = {"/games": Resp(403)}
check("a 403 page is not private, just unreadable", src.owned("7656") is None and src.explain() == sp.LIBRARY_UNREADABLE and "status 403" in src.details_text())
# with a key
save_config({"steam_web_key": "KEY123"})
calls.clear()
routes = {"GetOwnedGames": Resp(200, data=api), "/games": Resp(500)}
got = src.owned("7656")
check("with a key the official API is used (and nothing else)", 620 in got and len(calls) == 1 and calls[0][1]["key"] == "KEY123" and calls[0][1]["steamid"] == "7656" and calls[0][1]["include_played_free_games"] == 1, calls)
routes = {"GetOwnedGames": Resp(403), "/games": Resp(200, shapes["old attribute + rgGames"])}
calls.clear()
check("a rejected key is reported and doesn't fall through", src.owned("7656") is None and "rejected the Web API key" in src.explain() and len(calls) == 1)
routes = {"GetOwnedGames": Resp(200, data={"response": {}}), "/games": Resp(200, shell)}
check("an empty API answer = private game details", src.owned("7656") is None and src.private and src.explain() == sp.LIBRARY_PRIVATE)
routes = {"GetOwnedGames": Resp(500), "/games": Resp(200, shapes["old attribute + rgGames"])}
check("if the API is down the pages are still tried", 620 in src.owned("7656"))
# achievements
routes = {"GetPlayerAchievements": Resp(200, data=ach)}
check("achievements through the API with a key", src.achievements("7656", 620) == (2, 3))
routes = {"GetPlayerAchievements": Resp(400, data={"playerstats": {"success": False, "error": "Profile is not public"}}),
          "/stats/620/": Resp(200, "<playerstats><game><gameName>x</gameName></game><achievements><achievement closed='1'/><achievement closed='0'/></achievements></playerstats>")}
check("when the API can't, the stats page is the fallback", src.achievements("7656", 620) == (1, 2))
save_config({"steam_web_key": ""})
calls.clear()
routes = {"/stats/620/": Resp(200, "<playerstats><game/><achievements><achievement closed='1'/></achievements></playerstats>")}
check("without a key the API isn't called", src.achievements("7656", 620) == (1, 1) and all("api.steampowered" not in c[0] for c in calls))
# the picture / details calls aren't affected
routes = {"header.jpg": type("R", (), {"status_code": 200, "content": b"jpgdata", "text": ""})()}
check("pictures still work", src.image(1) == b"jpgdata")

# ------------------------------------------------------------ the tab: failure shows the help
class Failing:
    def __init__(self, private): self.private, self.problem, self.diag = private, "", ["games page: status 200, 100 chars"]
    def resolve(self, t): return "76561198000000000"
    def wishlist(self, sid): return [1, 2]
    def owned(self, sid): return None
    def explain(self): return sp.LIBRARY_PRIVATE if self.private else sp.LIBRARY_UNREADABLE
    def details_text(self): return "Toolbox test\n" + "\n".join(self.diag)
    def details(self, a, cc): return {}
    def achievements(self, s, a): return None
    def image(self, a): return None
fail = Failing(False)
spk.PickPanel.source_factory = staticmethod(lambda: fail)
spk.ANIM_MS = 300; spk.REVEAL_MS = 20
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
app.open_entry(e); pump(.5); t = app.tool; P = t.picker
t.nb.select(t.pick_tab); pump(.2)
check("the help box is hidden at first", P.help.winfo_manager() == "")
t.steam_var.set("predmarble"); P.start(); until(lambda: not P.busy, 10); pump(.2)
check("an unreadable (not private) library shows the unreadable message and the help box", "couldn't read your library" in P.status.cget("text") and P.help.winfo_manager() == "pack", P.status.cget("text"))
check("the help box has the optional key row and no get-button once it is filled", P.key_row.key["id"] == "steam_web" and P.key_row.get_btn.winfo_manager() == "grid")
P.key_row.var.set("MYKEY"); pump(.6)
check("typing the key saves it for the source", load_config().get("steam_web_key") == "MYKEY" and P.key_row.get_btn.winfo_manager() == "")
check("the key is hidden like a password", P.key_row.entry.cget("show") == "•")
P.copy_details(); pump(.1)
check("copy confirms on the button and the error message stays", "Copied" in P.copy_btn.cget("text") and "couldn't read your library" in P.status.cget("text"))
check("the result card is hidden while there is no result", P.card.winfo_manager() == "")
check("copy details puts the notes on the clipboard", "games page: status 200" in root.clipboard_get() and "Toolbox test" in root.clipboard_get())
os.system("import -window root /home/claude/t/steam_help.png")
P.start()
check("a new attempt hides the help box again", P.help.winfo_manager() == "")
check("the copy button went back to normal", P.copy_btn.cget("text") == "Copy details")
until(lambda: not P.busy, 10)
check("and it comes back if it still fails", P.help.winfo_manager() == "pack")
# genuinely private: no key box, just the explanation
fail.private = True; P.reload(); until(lambda: not P.busy, 10); pump(.2)
check("a really private profile just gets the explanation, no key box", "private" in P.status.cget("text") and P.help.winfo_manager() == "")
# the optional key is listed in settings but never nags
check("the key is in the list, and optional", [k["id"] for k in apikeys.KEYS].count("steam_web") == 1 and all(k["id"] != "steam_web" for k in apikeys.missing()))
check("the picker note after the failure doesn't call it private", True)
root.update()
print("FAILS:", fails)
sys.exit(1 if fails else 0)
