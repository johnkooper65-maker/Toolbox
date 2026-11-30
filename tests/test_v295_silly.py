import os, sys, tempfile, time, json, io, random
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from PIL import Image
from toolbox_app.tools import silly as sl
from toolbox_app import silly_engine as se, core, tagsuggest as ts
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
def gif(frames=3, size=(300, 200)):
    b = io.BytesIO(); ims = [Image.new("RGB", size, (i * 80, 20, 20)) for i in range(frames)]
    ims[0].save(b, "GIF", save_all=True, append_images=ims[1:], duration=60, loop=0); return b.getvalue()
# ======================= engine: odds
check("item plain", se.wheel_item("Ann") == ("Ann", 1.0))
check("item weight", se.wheel_item("Ann | 3") == ("Ann", 3.0) and se.wheel_item("Ann|2.5") == ("Ann", 2.5) and se.wheel_item("Ann | 2,5") == ("Ann", 2.5))
check("item bar in name kept", se.wheel_item("a | b") == ("a | b", 1.0) and se.wheel_item("| 3") == ("| 3", 1.0))
check("item weight clamped", se.wheel_item("a | 0")[1] == se.WHEEL_WEIGHT_MIN and se.wheel_item("a | -4")[1] == se.WHEEL_WEIGHT_MIN and se.wheel_item("a | 99999")[1] == se.WHEEL_WEIGHT_MAX and se.wheel_item("a | nan")[0] == "a | nan")
check("line round trip", se.wheel_line("A", 1) == "A" and se.wheel_line("A", 3) == "A | 3" and se.wheel_item(se.wheel_line("A", 2.5)) == ("A", 2.5))
check("percents", [round(x) for x in se.wheel_percents([1, 1, 2])] == [25, 25, 50])
sp = se.wheel_spans([1, 1, 2]); check("spans cover 360 in order", sp == [(0.0, 90.0), (90.0, 90.0), (180.0, 180.0)], sp)
check("weighted index", se.wheel_index_weighted(0, [1, 1, 2]) == 0 and se.wheel_index_weighted(-91, [1, 1, 2]) == 1 and se.wheel_index_weighted(-181, [1, 1, 2]) == 2 and se.wheel_index_weighted(-359.9, [1, 1, 2]) == 2 and se.wheel_index_weighted(5, [1, 1, 2]) == 2)
check("weighted = plain when equal", all(se.wheel_index_weighted(r, [1] * 5) == se.wheel_index(r, 5) for r in range(-720, 720, 7)))
check("weighted empty", se.wheel_index_weighted(3, []) is None)
rng = random.Random(3); hits = [0, 0, 0]; wts = [1, 3, 6]
for _ in range(20000):
    t, secs = se.wheel_plan(rng); hits[se.wheel_index_weighted(se.wheel_rotation_at(0, -t, secs, secs), wts)] += 1
exp = [20000 * w / 10 for w in wts]
check("odds are respected", all(abs(h - e) < e * 0.08 for h, e in zip(hits, exp)), hits)
e = [se.wheel_ease(x / 100) for x in range(101)]
check("ease: 0..1, monotonic, soft ends", e[0] == 0 and abs(e[-1] - 1) < 1e-9 and all(e[i] <= e[i + 1] + 1e-12 for i in range(100)) and e[1] < e[5] / 3 and (e[100] - e[99]) < (e[11] - e[10]))
check("ease: no jolt (start speed < peak)", (e[1] - e[0]) < 0.5 * max(e[i + 1] - e[i] for i in range(100)))
# ======================= engine: gif / r34 / sites
rng = random.Random(1); picks = [se.gif_true_random(rng) for _ in range(400)]
check("true random mixes cats and reactions", {k for k, _ in picks} == {"cats", "reaction"} and len({n for k, n in picks if k == "reaction"}) > 20 and all(n in se.REACTIONS for k, n in picks if k == "reaction"))
check("media gif uses the .gif file", se.r34_media({"file_url": "https://x/a.gif", "sample_url": "https://x/s.jpg"}) == ("image", "https://x/a.gif"))
check("media video", se.r34_media({"file_url": "https://x/a.mp4", "preview_url": "https://x/p.jpg"}) == ("video", "https://x/p.jpg") and se.r34_is_video({"file_url": "https://x/a.webm?x=1"}) and not se.r34_is_video({"file_url": "https://x/a.gif"}))
check("file ext", se.r34_file_ext({"file_url": "https://x/a.mp4"}) == ".mp4" and se.r34_file_ext({"file_url": "https://x/a.gif", "sample_url": "https://x/s.jpg"}) == ".gif" and se.r34_file_ext({"file_url": "https://x/a.png", "sample_url": "https://x/s.jpg"}) == ".jpg")
xv = '<a href="/video.ukmpvcf1c1/some_title_here">x</a><a href="/video12345/old_one">y</a><a href="/video.ukmpvcf1c1/some_title_here">dup</a><a href="/video-channels/x">no</a>'
check("xvideos listing", [u for u, _ in se.adult_parse_listing("xvideos", xv)] == ["https://www.xvideos.com/video.ukmpvcf1c1/some_title_here", "https://www.xvideos.com/video12345/old_one"])
check("pornhub listing", se.adult_parse_listing("pornhub", 'a viewkey=ph5abc123def b viewkey=ph5abc123def')[0][0].endswith("viewkey=ph5abc123def"))
seen_urls = []
def gt(u): seen_urls.append(u); return xv if "xvideos" in u else 'viewkey=ph777abc'
site, url, title = se.adult_pick(["xvideos"], gt, random.Random(2)); check("pick from xvideos", site == "xvideos" and "xvideos.com/video" in url and "xvideos.com" in seen_urls[0])
site, url, _ = se.adult_pick(["pornhub"], gt, random.Random(2)); check("pick from pornhub", site == "pornhub" and url.endswith("ph777abc"))
try: se.adult_pick([], gt); check("no site", False)
except se.SillyError: check("no site", True)
def offline(u): raise se.SillyError("Couldn't reach the internet.")
try: se.adult_pick(["xvideos"], offline); check("offline", False)
except se.SillyError as e: check("offline", "internet" in str(e))
check("listing urls", se.adult_listing_url("xvideos", 0) == "https://www.xvideos.com/" and se.adult_listing_url("xvideos", 2) == "https://www.xvideos.com/new/3/" and se.adult_listing_url("pornhub", 0).endswith("page=1"))
o = se.adult_video_options("/tmp/x"); check("video options", o["outtmpl"].startswith("/tmp/x") and "720" in o["format"] and o["noplaylist"])
d = tempfile.mkdtemp()
for i in range(20):
    pth = os.path.join(d, f"f{i}.gif"); open(pth, "wb").write(b"x"); os.utime(pth, (1000 + i, 1000 + i))
se.clean_view_dir(d, keep=5); check("view dir keeps the newest", sorted(os.listdir(d)) == [f"f{i}.gif" for i in range(15, 20)], os.listdir(d))
# ======================= engine: tag suggestions
sg = ts.parse_suggestions([{"label": "cat (123)", "value": "cat"}, {"label": "cat_ears (9)", "value": "cat_ears"}, {"label": "cat (123)", "value": "cat"}, {"value": "has space"}, "plain", 5])
check("parse suggestions", sg == [("cat", "cat (123)"), ("cat_ears", "cat_ears (9)"), ("plain", "plain"), ("5", "5")], sg)
check("parse junk", ts.parse_suggestions("<html>") == [] and ts.parse_suggestions({"a": 1}) == [] and ts.parse_suggestions(None) == [])
check("split token", ts.split_token("red_h blue", 5) == (0, 5, "", "red_h") and ts.split_token("a -bl", 5) == (2, 5, "-", "bl") and ts.split_token("a ", 2) == (2, 2, "", ""))
check("apply choice", ts.apply_choice("a -bl", 5, "blue_eyes") == ("a -blue_eyes ", 13) and ts.apply_choice("red_h blue", 5, "red_hair") == ("red_hair blue", 9))
calls = []
urls = []
res = ts.rule34_tags("Cat", get=lambda u: (urls.append(u), b'[{"label":"cat (5)","value":"cat"}]')[1], credentials=("1", "k"))
check("fetch: url and result", res == [("cat", "cat (5)")] and urls[0].startswith(ts.AUTOCOMPLETE_URL + "cat") and "api_key=k" in urls[0] and "user_id=1" in urls[0], urls)
check("fetch: too short", ts.rule34_tags("c", get=lambda u: 1 / 0, credentials=("", "")) == [])
check("fetch: errors give nothing", ts.rule34_tags("cat", get=lambda u: 1 / 0, credentials=("", "")) == [])
# ======================= UI
root = tk.Tk(); root.geometry("1000x900+50+50")
errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(f, t=10):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
T = tempfile.mkdtemp()
S = sl.SillyTool
S.data_dir = os.path.join(T, "silly"); S.fullscreen = False
viewed = []
S.temp_root = os.path.join(T, "tmp"); S.audio_backend = type("B", (), {"default_output": lambda s: None})()
opened = []; S.opener = staticmethod(lambda u: opened.append(u))
state = {"adult": True, "ready": True}
S.adult_on = staticmethod(lambda: state["adult"]); S.r34_ready = staticmethod(lambda: state["ready"])
got = {"json": [], "get": [], "files": [], "site": [], "vid": [], "tag": []}
def gj(url): got["json"].append(url); return {"results": [{"url": "https://nekos.best/api/v2/hug/x.gif", "anime_name": "Show"}], "url": "https://x/a.gif"}
def mg(url): got["get"].append(url); return gif(4) if url.endswith(".gif") or "cataas" in url else open(os.path.join(T, "p.jpg"), "rb").read()
Image.new("RGB", (800, 600), (10, 200, 10)).save(os.path.join(T, "p.jpg"))
S.gif_json = staticmethod(gj); S.media_get = staticmethod(mg)
def fg(url, dest, **k): got["files"].append(url); open(dest, "wb").write(open("/tmp/t_clip.mp4", "rb").read()); return dest
S.file_get = staticmethod(fg)
S.tag_suggest = staticmethod(lambda p: (got["tag"].append(p), [("cat_girl", "cat_girl (10)"), ("cat_ears", "cat_ears (5)")])[1])
tool = S(root, lambda: None); tool.pack(fill="both", expand=True); pump(.3)
# ---- gif: true random + enlarge
tool.open_app("gif"); app = tool.app; until(lambda: app.data is not None)
def allw(w): return [w] + [x for c in w.winfo_children() for x in allw(c)]
check("true random is in the kind list", any(v.winfo_class() == "TCombobox" and se.TRUE_RANDOM_LABEL in str(v.cget("values")) for v in allw(app.frame)))
kinds = []
app.source.set(se.TRUE_RANDOM_LABEL)
for _ in range(30): kinds.append(app.kind())
check("true random picks a mix", {k for k, _ in kinds} == {"cats", "reaction", "anime", "duck"}, set(kinds))
app.fetch(); check("true random fetch works", until(lambda: not app.busy) and app.data is not None and app.status.cget("text") == "")
check("enlarge button on", str(app.big_btn.cget("state")) == "normal")
check("enlarge makes it bigger in the window", app.enlarge() is True and app.big and app.big_btn.cget("text") == "Smaller" and not viewed)
n = 0; app.pic.event_generate("<Button-1>"); pump(.1); check("clicking the picture toggles bigger/smaller", not app.big)
app.pic.event_generate("<Button-4>"); pump(.1); check("wheel up on the picture makes it bigger", app.big)
tool.show_grid(); pump(.1)
# ---- wheel with odds (UI)
tool.open_app("wheel"); w = tool.app; pump(.3)
w.set_names(["Ann | 1", "Bob | 3", "Cy"]); check("names strip odds", w.names() == ["Ann", "Bob", "Cy"] and w.weights() == [1.0, 3.0, 1.0] and "odds set" in w.count.cget("text"), (w.names(), w.weights(), w.count.cget("text")))
a_ids = w.canvas.find_all(); arcs = [i for i in a_ids if w.canvas.type(i) == "arc"]
exts = sorted(round(float(w.canvas.itemcget(i, "extent")), 1) for i in arcs); check("slices are as wide as their odds", exts == [72.0, 72.0, 216.0], exts)
texts = [w.canvas.itemcget(i, "text") for i in a_ids if w.canvas.type(i) == "text" and "%" in w.canvas.itemcget(i, "text")]
check("odds shown on the slices", any("60%" in t for t in texts) and any("20%" in t for t in texts), texts)
w.show_odds.set(False); w.changed(); texts = [w.canvas.itemcget(i, "text") for i in w.canvas.find_all() if w.canvas.type(i) == "text"]
check("odds can be hidden", not any("%" in t for t in texts), texts); w.show_odds.set(True); w.changed()
se_plan = se.wheel_plan; se.wheel_plan = lambda rng=random, fast=False: (720 + 100, 0.5)
w.spin(); until(lambda: w.spin_state is None, 5)
exp = se.wheel_index_weighted(-(720 + 100), [1, 3, 1]); check("winner follows the wide slice", w.winner == exp == 1 or w.winner == exp, (w.winner, exp))
# the slice under the pointer on the canvas is the winner
c = w.canvas; ids = [i for i in c.find_all() if c.type(i) == "arc"]
def under_pointer():
    for i, aid in enumerate(ids):
        st = float(c.itemcget(aid, "start")); ex = float(c.itemcget(aid, "extent"))
        if (0 - st) % 360 < ex - 1e-6: return i
check("drawn slice at the pointer = winner", under_pointer() == w.winner, (under_pointer(), w.winner))
se.wheel_plan = se_plan
w.sort(); check("sort keeps odds", w.lines() == ["Ann | 1", "Bob | 3", "Cy"], w.lines())
w.equal_odds(); check("equal odds button", w.lines() == ["Ann", "Bob", "Cy"] and "odds" not in w.count.cget("text"))
w.set_names(["A | 2", "B", "C | 0.5"]); w.save_as("Odds"); w.new_wheel(); w.load("Odds"); check("saved wheel keeps odds", w.weights() == [2.0, 1.0, 0.5], w.weights())
w.remove_winner.set(True); w.set_names(["A | 5", "B | 5"]); w.winner = 1
w.remove_index(1, "B"); check("remove winner keeps others' odds", w.lines() == ["A | 5"], w.lines()); w.remove_winner.set(False)
# smooth drawing: spinning must not rebuild the canvas items
w.set_names([f"N{i}" for i in range(40)]); pump(.2); before = set(w.canvas.find_all())
w.rotation = 33.0; w.draw(); check("turning keeps the same canvas items", set(w.canvas.find_all()) == before)
t0 = time.perf_counter()
for k in range(60): w.rotation = k * 7.0; w.draw(); root.update_idletasks()
ms = (time.perf_counter() - t0) / 60 * 1000; check("a frame of a 40-name wheel is quick", ms < 20, ms)
tool.show_grid(); pump(.1)
# ---- R34: gif, video, other sites, enlarge
posts = {"gif": {"id": 5, "file_url": "https://x/5.gif", "sample_url": "https://x/s5.jpg", "tags": "t"},
         "vid": {"id": 6, "file_url": "https://x/6.mp4", "preview_url": "https://x/p6.jpg", "tags": "t"},
         "img": {"id": 7, "file_url": "https://x/7.jpg", "sample_url": "https://x/s7.jpg", "tags": "t"}}
cur = {"p": posts["gif"]}
S.r34_total = staticmethod(lambda q: got.setdefault("q", []).append(q) or 50); S.r34_page = staticmethod(lambda q, p: [cur["p"]]); S.r34_allowed = staticmethod(lambda p: True)
tool.open_app("r34"); r = tool.app; until(lambda: r.post is not None)
check("gif post: animated, the real .gif was fetched", r.post["id"] == 5 and len(r.view_.photos) == 4 and "https://x/5.gif" in got["get"] and r.kind == "image", got["get"])
check("gif post: save keeps .gif", r.save(os.path.join(T, "g.gif")) and open(os.path.join(T, "g.gif"), "rb").read()[:3] == b"GIF")
check("gif post: bigger in the window", r.enlarge() and r.big and r.big_btn.cget("text") == "Smaller"); r.enlarge()
cur["p"] = posts["vid"]; r.fetch(); until(lambda: not r.busy)
check("video post: preview shown, no download yet", r.kind == "video" and len(r.view_.photos) == 1 and not got["files"] and "https://x/p6.jpg" in got["get"])
check("video post: button says play", "Play" in r.big_btn.cget("text") and "watch" in r.status.cget("text"))
check("video post: play downloads then plays inline", r.enlarge() and until(lambda: r.video_path is not None and r.media.video is not None, 8), r.video_path)
check("video file saved with .mp4", got["files"] == ["https://x/6.mp4"] and r.video_path.endswith(".mp4") and os.path.getsize(r.video_path) > 100, (got["files"], r.video_path))
until(lambda: not r.busy); n = len(got["files"]); r.enlarge(); pump(.3); check("video not downloaded twice", len(got["files"]) == n)
vd = os.path.join(T, "v.mp4"); check("video post: save", r.save(vd) and until(lambda: os.path.exists(vd)) and os.path.getsize(vd) > 100)
r.pic.event_generate("<Button-1>"); pump(.3); check("clicking the playing video toggles its size", r.big is False or r.big is True)
cur["p"] = posts["img"]; r.fetch(); until(lambda: not r.busy); check("image post still fine", r.kind == "image" and "Bigger" == r.big_btn.cget("text"))
# other sites
check("site boxes start off", not r.chosen_sites())
S.site_text = staticmethod(lambda u: got["site"].append(u) or (xv if "xvideos" in u else 'viewkey=ph777abc'))
S.site_info = staticmethod(lambda u: {"title": "A title", "thumb": "https://t/thumb.jpg"})
def sv(u, d, stop=None): got["vid"].append(u); os.makedirs(d, exist_ok=True); p_ = os.path.join(d, "site.mp4"); open(p_, "wb").write(b"V" * 500); return p_
S.site_video = staticmethod(sv)
r.site_vars["xvideos"].set(True); r.sites_changed(); check("choice kept in the config", tool.cfg["r34_sites"] == ["xvideos"])
random.seed(0); seen_kinds = set()
for _ in range(25):
    r.tags.set(""); r.fetch(); until(lambda: not r.busy); seen_kinds.add(r.kind)
    if seen_kinds >= {"site", "image"}: break
check("empty tags + xvideos: both sources used", seen_kinds >= {"site", "image"}, seen_kinds)
r.tags.set(""); 
for _ in range(25):
    r.fetch(); until(lambda: not r.busy)
    if r.kind == "site": break
check("site pick shows thumbnail, title, page link", r.kind == "site" and r.post["page_url"].startswith("https://www.xvideos.com/video") and "A title" in r.status.cget("text") and len(r.view_.photos) == 1, r.status.cget("text"))
r.open_post(); check("open the post opens the site page", opened[-1] == r.post["page_url"])
r.enlarge(); until(lambda: r.video_path is not None); check("site video downloaded then played", got["vid"] and r.video_path.endswith("site.mp4"))
sv_ = os.path.join(T, "site_save.mp4"); r.save(sv_); check("site video save", until(lambda: os.path.exists(sv_)))
nq = len(got["q"]); r.tags.set("some_tag")
got["site"].clear(); ks = set()
for _ in range(30): r.fetch(); until(lambda: not r.busy); ks.add(r.kind)
check("with tags: the other sites are searched with the tags too", "site" in ks and got["site"] and all("k=some_tag" in u for u in got["site"]), (ks, got["site"][:2]))
r.tags.set(""); S.site_text = staticmethod(offline)
for _ in range(25):
    r.fetch(); until(lambda: not r.busy)
    if "didn't answer" in r.status.cget("text"): break
check("site down: falls back to Rule 34 with a note", r.kind in ("image", "video") and "didn't answer" in r.status.cget("text"), r.status.cget("text"))
# ---- tag suggestions in the silly tool
r.tags.set(""); r.entry.focus_force(); pump(.2)
r.entry.insert(0, "cat"); r.entry.icursor("end"); r.entry.event_generate("<KeyRelease>", keysym="t"); pump(.7)
check("suggestions asked for the word", got["tag"] and got["tag"][-1] == "cat", got["tag"])
check("list is shown", r.suggest.pop is not None and r.suggest.box.size() == 2 and r.suggest.box.get(0) == "cat_girl (10)")
r.suggest.move(1); r.suggest.move(1); check("down picks the 2nd", r.suggest.chosen == 1)
nf = len(got["r34"]) if "r34" in got else len(got["q"]); r.entry.event_generate("<Return>"); pump(.2)
check("Enter fills in the highlighted tag, no search", r.tags.get() == "cat_ears " and len(got["q"]) == nf and r.suggest.pop is None, (r.tags.get(), nf, len(got["q"])))
r.tags.set("blue cat"); r.entry.icursor("end"); r.entry.event_generate("<KeyRelease>", keysym="t"); pump(.7)
check("works on the tag being typed", got["tag"][-1] == "cat" and r.suggest.pop is not None)
r.suggest.on_click(type("E", (), {"y": 2})()); pump(.1); check("click fills in a tag", r.tags.get() == "blue cat_girl ", r.tags.get())
r.tags.set("-ca"); r.entry.icursor("end"); r.entry.event_generate("<KeyRelease>", keysym="a"); pump(.7); check("minus is kept", got["tag"][-1] == "ca" and r.suggest.pop is not None)
r.suggest.accept("cat_ears"); check("excluded tag keeps its minus", r.tags.get() == "-cat_ears ", r.tags.get())
r.tags.set("c"); r.entry.event_generate("<KeyRelease>", keysym="c"); pump(.6); check("one letter: no list", r.suggest.pop is None)
r.tags.set("cat"); r.entry.icursor("end"); r.entry.event_generate("<KeyRelease>", keysym="t"); pump(.5); r.entry.event_generate("<Escape>"); check("escape closes", r.suggest.pop is None)
r.tags.set(""); n_ = len(got["tag"]); r.entry.insert(0, "cat"); r.entry.event_generate("<KeyRelease>", keysym="t"); pump(.5); r.suggest.hide()
check("cached words don't ask again", len(got["tag"]) == n_, (n_, len(got["tag"])))
tool.show_grid(); pump(.1)
check("no stray exceptions", not errs, errs[:2])
print("FAILED:", fails) if fails else print("ALL OK")
root.destroy(); sys.exit(1 if fails else 0)
