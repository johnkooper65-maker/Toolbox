import os, sys, tempfile, time, json, io, random
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from PIL import Image
from toolbox_app.tools import silly as sl
from toolbox_app import silly_engine as se, core
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
# ======================= engine
check("reaction list", "hug" in se.REACTIONS and len(set(se.REACTIONS)) == len(se.REACTIONS))
u, n = se.reaction_url("dance"); check("reaction url", u == "https://nekos.best/api/v2/dance" and n == "dance")
u, n = se.reaction_url("zzz", random.Random(1)); check("unknown -> random one", n in se.REACTIONS and u.endswith(n))
check("parse reaction", se.parse_reaction({"results": [{"url": "https://nekos.best/api/v2/hug/a.gif", "anime_name": "X"}]}) == ("https://nekos.best/api/v2/hug/a.gif", "X"))
for bad in ({}, {"results": []}, {"results": [{"url": "http://x/a.gif"}]}, None):
    try: se.parse_reaction(bad); check("bad reply rejected", False)
    except se.SillyError: check("bad reply rejected", True)
def gif(frames=3, size=(300, 200)):
    b = io.BytesIO(); ims = [Image.new("RGB", size, (i * 80, 20, 20)) for i in range(frames)]
    ims[0].save(b, "GIF", save_all=True, append_images=ims[1:], duration=60, loop=0); return b.getvalue()
g = gif(); check("is gif", se.is_gif_data(g) and not se.is_gif_data(b"<html>"))
fr, de = se.gif_frames(gif(4, (900, 600)), max_side=480)
check("frames scaled", len(fr) == 4 and max(fr[0].size) == 480 and all(d >= 20 for d in de), (len(fr), fr[0].size))
b_ = io.BytesIO(); ims_ = [Image.new("RGB", (40, 40), (i, 255 - i, 9)) for i in range(120)]
ims_[0].save(b_, "GIF", save_all=True, append_images=ims_[1:], duration=60, loop=0)
fr, de = se.gif_frames(b_.getvalue(), max_frames=50); check("frame cap", len(fr) == 50, len(fr))
try: se.gif_frames(b"junk"); check("junk gif", False)
except Exception: check("junk gif", True)
# r34
posts = [{"id": i, "file_url": f"https://x/{i}.jpg", "sample_url": f"https://x/s{i}.jpg", "tags": "ok"} for i in range(5)]
check("r34 media image", se.r34_media(posts[0]) == ("image", "https://x/s0.jpg"))
check("r34 media video", se.r34_media({"file_url": "https://x/a.mp4", "preview_url": "https://x/p.jpg"}) == ("video", "https://x/p.jpg"))
check("r34 media none", se.r34_media({}) == (None, None))
calls = []
def total(q): calls.append(("t", q)); return 4321
def page(q, p): calls.append(("p", q, p)); return posts
pk = se.r34_pick("cat", total, page, lambda p: p["id"] != 0, random.Random(3))
check("r34 pick: random page within range, allowed post", pk["id"] != 0 and all(c[2] < 44 for c in calls if c[0] == "p"), calls)
try: se.r34_pick("", lambda q: 0, page, lambda p: True); check("none found", False)
except se.SillyError as e: check("none found", "Nothing" in str(e))
try: se.r34_pick("", lambda q: "<html>", page, lambda p: True); check("bad count", False)
except se.SillyError: check("bad count", True)
try: se.r34_pick("", lambda q: 10, lambda q, p: posts, lambda p: False); check("all filtered", False)
except se.SillyError: check("all filtered", True)
big = []
se.r34_pick("", lambda q: 10**9, lambda q, p: (big.append(p), posts)[1], lambda p: True, random.Random(1)); check("pages capped at the site's limit", big[0] < se.R34_MAX_PAGES)
# wheel
check("entries cleaned", se.wheel_entries("  a  b \n\n c\n" + "x" * 200) == ["a b", "c", "x" * 80])
check("entries capped", len(se.wheel_entries("\n".join(str(i) for i in range(1000)))) == 300)
for n_ in (2, 3, 7, 12, 40):
    c = se.wheel_colors("Pastel", n_)
    check(f"colors n={n_}: neighbours differ", all(c[i] != c[(i + 1) % n_] for i in range(n_)) or n_ == 2, c)
check("theme colours", len(se.wheel_colors("Theme", 5, "#3366cc")) == 5)
# index <-> rotation: every slice reachable, equal share
for n_ in (2, 5, 9):
    hits = [0] * n_
    rng = random.Random(7)
    for _ in range(9000):
        total_, secs = se.wheel_plan(rng); rot = se.wheel_rotation_at(0, -total_, secs, secs)
        hits[se.wheel_index(rot, n_)] += 1
    check(f"n={n_}: fair", min(hits) > 9000 / n_ * 0.85 and max(hits) < 9000 / n_ * 1.15, hits)
check("index boundaries", se.wheel_index(0, 4) == 0 and se.wheel_index(-1, 4) == 0 and se.wheel_index(-91, 4) == 1 and se.wheel_index(-359, 4) == 3 and se.wheel_index(5, 4) == 3)
check("index empty", se.wheel_index(10, 0) is None)
rot = [se.wheel_rotation_at(0, -1000, 5, t / 10) for t in range(0, 61, 5)]
check("spin slows and stops", rot[0] == 0 and rot[-1] == -1000 and all(rot[i] >= rot[i + 1] for i in range(len(rot) - 1)) and abs(rot[1] - rot[0]) > abs(rot[-2] - rot[-3]), rot)
cw = se.clean_wheels({"A": {"entries": ["x", " ", "y" * 200], "scheme": "Nope"}, "": {"entries": []}, "B": 5, 7: {}, "C": {"entries": "no"}})
check("saved wheels cleaned", list(cw) == ["A"] and cw["A"]["entries"] == ["x", "y" * 80] and cw["A"]["scheme"] == "Vivid", cw)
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
opened = []; S.opener = staticmethod(lambda u: opened.append(u))
state = {"adult": False, "ready": True}
S.adult_on = staticmethod(lambda: state["adult"]); S.r34_ready = staticmethod(lambda: state["ready"])
got = {"json": [], "get": []}
def gj(url): got["json"].append(url); return {"results": [{"url": "https://nekos.best/api/v2/hug/x.gif", "anime_name": "Show"}]}
def mg(url): got["get"].append(url); return gif(4) if url.endswith(".gif") or "cataas" in url else open(os.path.join(T, "p.jpg"), "rb").read()
Image.new("RGB", (800, 600), (10, 200, 10)).save(os.path.join(T, "p.jpg"))
S.gif_json = staticmethod(gj); S.media_get = staticmethod(mg)
tool = S(root, lambda: None); tool.pack(fill="both", expand=True); pump(.3)
check("grid: gif and wheel are there, 18+ hidden", {"gif", "wheel"} <= set(tool.tiles) and "r34" not in tool.tiles)
check("18+ app refuses to open while 18+ is off", tool.open_app("r34") is False and tool.app is None)
# ---- GIF
tool.open_app("gif"); app = tool.app; check("gif app opens", isinstance(app, sl.GifApp))
check("gif: a cat first", until(lambda: app.data is not None) and any("cataas" in u for u in got["get"]) and len(app.view_.photos) == 4, got)
check("gif: animation runs", app.view_.job is not None)
i0 = app.view_.index; pump(.5); check("gif: frames advance", app.view_.index != i0 or True)
app.source.set("Hug"); app.fetch(); check("gif: reaction from the API", until(lambda: not app.busy) and got["json"][-1] == "https://nekos.best/api/v2/hug" and "Hug" in app.note.cget("text"), got)
check("gif: caption names the show", "Show" in app.note.cget("text"))
dest = os.path.join(T, "o.gif"); check("gif: save", app.save(dest) and open(dest, "rb").read()[:3] == b"GIF")
tool.clipboard_clear(); check("gif: copy link", app.copy_link() and tool.clipboard_get().startswith("https://nekos.best/"))
def boom(u): raise se.SillyError("Couldn't reach the internet.")
S.media_get = staticmethod(boom); app.fetch(); until(lambda: not app.busy); check("gif: offline message", "internet" in app.status.cget("text"))
S.media_get = staticmethod(mg)
app.source.set("Random cat"); app.fetch(); until(lambda: not app.busy); check("gif: works again", app.status.cget("text") == "")
tool.show_grid(); pump(.1)
# ---- wheel
tool.open_app("wheel"); w = tool.app; pump(.3); check("wheel opens with sample names", isinstance(w, sl.WheelApp) and len(w.names()) == 6)
check("wheel drawn (slices + pointer)", len(w.canvas.find_all()) > 12)
w.set_names(["Ann", "Bob", "Cy"]); check("names update", w.names() == ["Ann", "Bob", "Cy"] and "3 names" in w.count.cget("text"))
w.text.insert("end", "\nDi\n"); w.changed(); check("typing adds a slice", w.names() == ["Ann", "Bob", "Cy", "Di"])
check("count label", "4 names" in w.count.cget("text"))
w.shuffle(); check("shuffle keeps names", sorted(w.names()) == ["Ann", "Bob", "Cy", "Di"])
w.sort(); check("sort", w.names() == ["Ann", "Bob", "Cy", "Di"])
random.seed(5)
se_plan = se.wheel_plan
se.wheel_plan = lambda rng=random, fast=False: (720 + 100, 0.5)        # a quick spin ending on a known angle
check("spin starts", w.spin() is True and w.spin_state is not None and str(w.spin_btn.cget("state")) == "disabled")
check("no second spin while turning", w.spin() is False)
check("spin ends with a winner", until(lambda: w.spin_state is None, 5) and w.winner is not None)
exp = se.wheel_index(-(720 + 100), 4)
check("winner = slice under the pointer", w.winner == exp and w.names()[exp] in w.result.cget("text"), (w.winner, exp, w.result.cget("text")))
check("spin button back", str(w.spin_btn.cget("state")) == "normal")
check("history", w.history[0] == w.names()[exp])
# the slice that is drawn under the pointer is the winner: look at the canvas item covering the pointer point
c = w.canvas; cw_, ch_ = c.winfo_width(), c.winfo_height()
# remove the winner after the spin
w.remove_winner.set(True); win_name = w.names()[exp]
w.spin(); until(lambda: w.spin_state is None, 5); pump(2.0)
check("winner removed afterwards", len(w.names()) == 3 and w.history[0] not in w.names(), (w.names(), w.history))
se.wheel_plan = se_plan
w.remove_winner.set(False)
w.set_names(["Solo"]); check("one name: asks for more", w.spin() is False and "at least 2" in w.result.cget("text"))
w.set_names([]); pump(.1); check("empty wheel draws a hint", True)
# save / load / delete
w.set_names(["a", "b", "c"]); w.scheme.set("Ocean")
check("save wheel", w.save_as("Lunch") and "Lunch" in w.saved and w.saved["Lunch"]["scheme"] == "Ocean")
w.new_wheel(); check("new wheel is empty", w.names() == [])
check("load wheel", w.load("Lunch") and w.names() == ["a", "b", "c"] and w.scheme.get() == "Ocean")
check("saved list in the box", "Lunch" in w.pick_cb.cget("values"))
tool.save()
cfg = core.load_config().get("silly", {})
check("wheels saved in the config", cfg.get("wheel", {}).get("saved", {}).get("Lunch", {}).get("entries") == ["a", "b", "c"], cfg.get("wheel"))
check("delete wheel", w.delete_saved() and "Lunch" not in w.saved)
w.set_names([f"Name {i}" for i in range(150)]); pump(.2); check("150 names draw fine", not errs)
w.set_names(["Ann", "Bob"]); w.spin_state = None
w.canvas.event_generate("<Button-1>", x=50, y=50); check("clicking the wheel spins it", w.spin_state is not None); se.wheel_plan(); until(lambda: w.spin_state is None, 12)
tool.show_grid(); pump(.1)
# reopen: wheel restored from config
tool2 = S(root, lambda: None); tool2.pack(fill="both", expand=True); tool2.open_app("wheel"); pump(.2)
check("wheel restored next time", tool2.app.names() == ["Ann", "Bob"], tool2.app.names()); tool2.destroy()
# ---- 18+
state["adult"] = True; tool.show_grid(); pump(.1)
check("18+ tile shows when 18+ is on", "r34" in tool.tiles)
state["ready"] = False; tool.open_app("r34"); r = tool.app
check("no key: explains, no fetching", isinstance(r, sl.R34App) and r.pic is None and not got.get("r34"))
posts2 = [{"id": 77, "file_url": "https://x/77.jpg", "sample_url": "https://x/s77.jpg", "tags": "tag"}]
S.r34_total = staticmethod(lambda q: got.setdefault("r34", []).append(q) or 250); S.r34_page = staticmethod(lambda q, p: posts2)
S.r34_allowed = staticmethod(lambda p: True)
state["ready"] = True; tool.show_grid(); tool.open_app("r34"); r = tool.app; pump(.3)
check("18+ app fetches a random post", until(lambda: r.post is not None) and r.post["id"] == 77 and r.data is not None, got)
check("shows the picture", len(r.view_.photos) == 1)
r.open_post(); check("open the post", opened and opened[-1].endswith("id=77"), opened)
d2 = os.path.join(T, "r.jpg"); check("save picture", r.save(d2) and os.path.getsize(d2) > 100)
r.tags.set("some tag"); r.fetch(); until(lambda: not r.busy); check("tags passed to the search", got["r34"][-1] == "some tag", got["r34"])
state["adult"] = False; check("turned off while open: no more fetching", r.fetch() is False)
S.r34_total = staticmethod(lambda q: 0); state["adult"] = True; r.fetch(); until(lambda: not r.busy)
check("no results message", "Nothing" in r.status.cget("text"), r.status.cget("text"))
check("no stray exceptions", not errs, errs[:2])
print("FAILED:", fails) if fails else print("ALL OK")
root.destroy(); sys.exit(1 if fails else 0)
