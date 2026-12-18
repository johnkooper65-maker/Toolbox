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
STATE = {"site_total": 45, "ll": {1: (30, 0), 2: (30, 0), 3: (10, 5)}, "ll_calls": [], "gb_calls": []}   # LoversLab page -> (files about the game, others); the last page has no "next"
def fake_fetch(url, timeout=30):
    if "Mod/Index" in url or "Util/Search" in url:
        pg = int(re.search(r"_nPage=(\d+)", url).group(1)); STATE["gb_calls"].append(pg)
        tot = STATE["site_total"]; n = max(0, min(20, tot - (pg - 1) * 20))
        recs = [{"_idRow": pg * 100 + i, "_sName": f"Site {pg}-{i}", "_aSubmitter": {"_sName": "bob"}, "_nLikeCount": i, "_aRootCategory": {"_sName": "Skins"}} for i in range(n)]
        return json.dumps({"_aMetadata": {"_nRecordCount": tot}, "_aRecords": recs}).encode()
    if "loverslab.com/search" in url:
        pg = int(re.search(r"page=(\d+)", url).group(1)); STATE["ll_calls"].append(pg)
        good, other = STATE["ll"].get(pg, (0, 0))
        h = ""
        for i in range(good):
            h += f"<h2 class='ipsStreamItem_title'><a href='https://www.loverslab.com/files/file/{1000 + pg * 100 + i}-x/'> Deadlock LL {pg}-{i}</a></h2><div data-findTerm> a Deadlock skin </div>"
        for i in range(other):
            h += f"<h2 class='ipsStreamItem_title'><a href='https://www.loverslab.com/files/file/{5000 + pg * 100 + i}-x/'> Sims 4 Outfit {pg}-{i}</a></h2><div data-findTerm> for the Sims </div>"
        if pg in STATE["ll"] and pg + 1 in STATE["ll"]:
            h += '<li class="ipsPagination_next"><a rel="next" href="x">Next</a></li>'
        return h.encode()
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
system.set_setting("adult_content", True)
D.set_path(dl); pump(.2); D.nb.select(D.browse_page)
check("the first page loads (All sources)", pump(5, lambda: not D.busy and len(D.items) > 0 and D.source_key() == ""), len(D.items))
check("All sources: the pager is the site's (3 pages)", D.pages == 3 and D.page == 1, (D.pages, D.page, D.page_label.cget("text")))
check("... and both sources are in the list", {i.get("source", "site") for i in D.items} == {"site", "loverslab"})
check("the LoversLab entry of the filter exists", "LoversLab" in list(D.source_box.cget("values")))
def pick_source(name):
    D.source_box.set(name); D.source_box.event_generate("<<ComboboxSelected>>"); pump(.2)
    return pump(8, lambda: not D.busy and D._src_loaded == D.source_key())
STATE["ll_calls"].clear(); STATE["gb_calls"].clear()
check("pick GameBanana: loaded", pick_source("GameBanana"))
check("GameBanana only: the site's own pages, nothing from LoversLab was asked for", STATE["ll_calls"] == [] and STATE["gb_calls"] == [1], STATE)
check("... every mod is the site's, 20 on the page", len(D.items) == 20 and not any(i.get("source") == "loverslab" for i in D.items), len(D.items))
check("... 3 pages, 45 mods", D.pages == 3 and D.total == 45 and "Page 1 of 3" in D.page_label.cget("text") and "45" in D.page_label.cget("text"), D.page_label.cget("text"))
D.go(3); pump(5, lambda: not D.busy and D.page == 3)
check("... the last page has the other 5", len(D.items) == 5 and str(D.next_btn.cget("state")) == "disabled", (len(D.items), D.next_btn.cget("state")))
STATE["ll_calls"].clear(); STATE["gb_calls"].clear()
check("pick LoversLab: loaded", pick_source("LoversLab"))
check("LoversLab only: no site page was asked for", STATE["gb_calls"] == [], STATE["gb_calls"])
check("... the result pages were read (1-3; one more may be tried in the same batch) and no more", {1, 2, 3} <= set(STATE["ll_calls"]) <= {1, 2, 3, 4} and len(STATE["ll_calls"]) <= 4, STATE["ll_calls"])
check("... 70 files about the game in 4 pages of 20, from page 1", D.page == 1 and D.pages == 4 and D.total == 70 and len(D.items) == 20 and all(i.get("source") == "loverslab" for i in D.items), (D.page, D.pages, D.total, len(D.items)))
check("... the pager says so", "Page 1 of 4" in D.page_label.cget("text") and "70" in D.page_label.cget("text"), D.page_label.cget("text"))
check("... the files of other games (Sims) are not counted", not any("Sims" in i["name"] for i in D.items))
first = [i["id"] for i in D.items]
n_calls = len(STATE["ll_calls"])
D.go(2); pump(5, lambda: not D.busy and D.page == 2)
check("page 2 is the next 20 and comes without asking LoversLab again", D.page == 2 and len(D.items) == 20 and not set(first) & {i["id"] for i in D.items} and len(STATE["ll_calls"]) == n_calls, (D.page, len(STATE["ll_calls"]), n_calls))
D.go(4); pump(5, lambda: not D.busy and D.page == 4)
check("the last page holds the remaining 10 and Next is off", len(D.items) == 10 and str(D.next_btn.cget("state")) == "disabled" and str(D.prev_btn.cget("state")) == "normal", (len(D.items), D.next_btn.cget("state")))
D.go(1); pump(5, lambda: not D.busy and D.page == 1)
check("Search (page 1) reads LoversLab afresh", len(STATE["ll_calls"]) > n_calls, STATE["ll_calls"])
check("back to All sources", pick_source("All sources") and D.pages == 3 and {i.get("source", "site") for i in D.items} == {"site", "loverslab"})
# a source with nothing: no pages to scroll through
STATE["ll"] = {1: (0, 4)}
check("LoversLab with no file about this game", pick_source("LoversLab"))
check("... no mods, one page, nothing to scroll", D.items == [] and D.pages == 1 and D.total == 0 and str(D.next_btn.cget("state")) == "disabled" and str(D.prev_btn.cget("state")) == "disabled" and D.page_label.cget("text") == "", (D.pages, D.total, D.page_label.cget("text")))
check("... and says so", "No mods found" in D.status.cget("text"), D.status.cget("text"))
STATE["site_total"] = 0
check("GameBanana with nothing", pick_source("GameBanana") and D.items == [] and D.pages == 1 and str(D.next_btn.cget("state")) == "disabled", (D.pages, D.total))
STATE["site_total"] = 45; STATE["ll"] = {1: (30, 0), 2: (30, 0), 3: (10, 5)}
# changing the source while a page loads waits for it
D.go(1); D.source_box.set("LoversLab"); D.source_changed()
check("changed while loading: it follows once that is done", pump(10, lambda: not D.busy and D._src_loaded == "loverslab" and D.pages == 4), (D._src_loaded, D.pages))
# a LoversLab failure is shown, not hidden
orig = me.ll_browse
me.ll_browse = lambda q, p=1: (_ for _ in ()).throw(me.ModError("LoversLab is down"))
D.go(1); pump(5, lambda: not D.busy)
check("LoversLab-only with LoversLab down says so", "LoversLab is down" in D.status.cget("text"), D.status.cget("text"))
me.ll_browse = orig
# 18+ off while LoversLab is picked: back to All sources
system.set_setting("adult_content", False)
D.adult_ui(); pump(8, lambda: not D.busy and D._src_loaded == "")
check("18+ off: the filter falls back to All sources and the list follows", D.source_key() == "" and D._src_loaded == "" and not any(i.get("source") == "loverslab" for i in D.items), (D.source_key(), D._src_loaded))
print("FAILS:", fails or "none")
root.destroy()
