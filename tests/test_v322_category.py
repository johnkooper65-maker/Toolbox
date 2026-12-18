import json, os, sys, tempfile, time, zipfile
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app import core, launcher, killswitch as ks, modmgr_engine as me, ll_engine, theme, system
from toolbox_app.core import save_config
from toolbox_app.tools import modmanager as mm

tmp = Path(tempfile.mkdtemp())
core.DATA_DIR = tmp / "data"; mm.CACHE = tmp / "data" / "modmanager"
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
ks.check_async = lambda *a, **k: None
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
import re
STATE = {"site_total": 90, "ll": {1: (30, 0), 2: (30, 0), 3: (10, 5)}, "ll_calls": [], "gb_calls": []}   # LoversLab page -> (files about the game, others); the last page has no "next"
def fake_fetch(url, timeout=30):
    if "Mod/Index" in url or "Util/Search" in url:
        pg = int(re.search(r"_nPage=(\d+)", url).group(1)); STATE["gb_calls"].append(pg)
        tot = STATE["site_total"]; n = max(0, min(20, tot - (pg - 1) * 20))
        cats = ["Skins", "Maps", "Audio", "Skins, Maps"]
        recs = [{"_idRow": pg * 100 + i, "_sName": f"Site {pg}-{i}", "_aSubmitter": {"_sName": "bob"}, "_nLikeCount": i,
                 "_aRootCategory": {"_sName": ("Rare" if (pg == 4 and i == 0) else cats[(pg * 20 + i) % 4])}} for i in range(n)]
        return json.dumps({"_aMetadata": {"_nRecordCount": tot}, "_aRecords": recs}).encode()
    if "loverslab.com/search" in url:
        return b""
    raise me.ModError("no " + url)
me.fetch = fake_fetch
me.steam_roots = lambda: []
class FakeLL:
    def logged_in(s): return False
    def member_name(s): return ""
mm._LL = FakeLL()
dl = tmp / "Deadlock"; (dl / "game" / "citadel").mkdir(parents=True)
(dl / "game" / "citadel" / "gameinfo.gi").write_text("{\n\tGame\tcitadel\n\tGame\tcore\n}\n")
me.r2_data_dir = lambda: None
root = tk.Tk(); root.geometry("1250x900+0+0")
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)  # SECRET_MM_BEFORE
app = launcher.Launcher(root); pump(.5)
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)
app.open_by_id("Mod manager"); pump(.6)
tool = app._opened_tool
D, R, C = tool.tab_objs[:3]
system.set_setting("adult_content", False)
D.set_path(dl); pump(.2); D.nb.select(D.browse_page)
check("first page loads", pump(5, lambda: not D.busy and len(D.items) > 0))
check("All categories: the site's own pager (90 mods = 5 pages)", D.pages == 5 and D.total == 90, (D.pages, D.total))
cats0 = list(D.cat_box.cget("values"))
check("the category list has the categories of the first page", "Skins" in cats0 and "Maps" in cats0 and "Rare" not in cats0, cats0)
def pick_cat(name):
    D.cat_box.set(name); D.cat_box.event_generate("<<ComboboxSelected>>"); pump(.2)
    return pump(10, lambda: not D.busy and D._cat_loaded == D.category_key())
STATE["gb_calls"].clear()
check("pick Audio: loaded", pick_cat("Audio"))
check("it read the pages (not just one)", set(STATE["gb_calls"]) >= {1, 2, 3, 4, 5}, STATE["gb_calls"])
audio = [(i, j) for i in range(1, 6) for j in range(min(20, 90 - (i - 1) * 20)) if ["Skins", "Maps", "Audio", "Skins, Maps"][(i * 20 + j) % 4] == "Audio"]
check("only Audio mods, all of them, on as many pages as they fill", len(D.items) == min(20, len(audio)) and all("Audio" in i["category"] for i in D.items) and D.total == len(audio) and D.pages == max(1, -(-len(audio) // 20)), (len(D.items), D.total, D.pages, len(audio)))
check("pager text matches", f"Page 1 of {D.pages}" in D.page_label.cget("text"), D.page_label.cget("text"))
check("the box still lists the other categories", {"Skins", "Maps", "Audio"} <= set(D.cat_box.cget("values")) and D.cat_box.get() == "Audio", D.cat_box.cget("values"))
calls = len(STATE["gb_calls"])
if D.pages > 1:
    D.go(2); pump(5, lambda: not D.busy and D.page == 2)
    check("page 2 of the category comes from what was read (no new requests)", D.page == 2 and len(STATE["gb_calls"]) == calls and all("Audio" in i["category"] for i in D.items), (D.page, len(STATE["gb_calls"]), calls))
STATE["gb_calls"].clear()
check("pick Rare (only on page 4)", pick_cat("Rare"))
check("one mod, one page, nothing to scroll", len(D.items) == 1 and D.pages == 1 and D.total == 1 and str(D.next_btn.cget("state")) == "disabled" and str(D.prev_btn.cget("state")) == "disabled", (len(D.items), D.pages, D.total))
check("... answered from what was read already", STATE["gb_calls"] == [], STATE["gb_calls"])
check("the status says how many", "1 mods in \"Rare\"" in D.status.cget("text"), D.status.cget("text"))
check("pick Skins: multi-category mods count", pick_cat("Skins") and all("Skins" in i["category"] for i in D.items) and D.total > 20)
STATE["site_total"] = 400
D._cat_cache = None
STATE["gb_calls"].clear()
check("a big list: only the first pages are read", pick_cat("Maps") and max(STATE["gb_calls"]) <= D.CAT_CRAWL_PAGES and "first 10 of 20 pages" in D.status.cget("text"), (STATE["gb_calls"], D.status.cget("text")))
STATE["site_total"] = 90; D._cat_cache = None
# back to all categories: the site's own pager again
check("All categories again", pick_cat("All categories") and D.pages == 5 and D._cat_universe is None and len(D.items) == 20, (D.pages, D._cat_universe))
# a category that is gone after a new search
D.go(1); pump(3, lambda: not D.busy)
D.cat_box.set("Maps"); D.category_changed(); pump(5, lambda: not D.busy and D._cat_loaded == "Maps")
STATE["gb_calls"].clear()
D.query.set("hello"); D.search(); pump(5, lambda: not D.busy)
check("a new search keeps the category and looks again", D._cat_loaded == "Maps" and set(STATE["gb_calls"]) >= {1, 2, 3, 4, 5} and all("Maps" in i["category"] for i in D.items), (D._cat_loaded, STATE["gb_calls"]))
# a failing page during the crawl is skipped, not fatal
D._cat_cache = None
orig = me.fetch
def flaky(url, timeout=30):
    if "_nPage=3" in url: raise me.ModError("page 3 broke")
    return orig(url, timeout)
me.fetch = flaky
D.go(1); pump(8, lambda: not D.busy)
check("a page that cannot be read is skipped", D.items and not D.status.cget("text").startswith("That"), D.status.cget("text"))
me.fetch = orig
# category while busy waits
D.go(1); D.cat_box.set("Audio"); D.category_changed()
check("category picked while loading: it follows", pump(10, lambda: not D.busy and D._cat_loaded == "Audio"))
# source filter + category
D._cat_cache = None
system.set_setting("adult_content", True)
D.adult_ui(); pump(.3)
D.source_box.set("GameBanana"); D.source_changed(); pump(8, lambda: not D.busy and D._src_loaded == "site")
check("GameBanana only + category Audio still filtered", D._cat_loaded == "Audio" and all("Audio" in i["category"] for i in D.items) and D.items, (D._cat_loaded, len(D.items)))
print("FAILS:", fails or "none")
root.destroy()
