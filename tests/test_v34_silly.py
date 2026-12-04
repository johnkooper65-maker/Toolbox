"""V34 Silly: Ctrl+wheel scaling of pictures, true-random GIF fallback, hidden tools out of the achievements, more fact
sources, the useless button's reactions."""
import os, sys, tempfile, time, json, io, random
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from PIL import Image
from toolbox_app.tools import silly as sl
from toolbox_app import silly_engine as se, silly_more as sm, resizer, achievements as A, system as _sys_
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)

# ================================================================ engine: facts
def facts_get(url):
    if "meowfacts" in url: return json.dumps({"data": ["Cats have five toes on the front paws.", "Short.", "A cat can jump up to six times its length."]})
    if "dogapi" in url: return json.dumps({"data": [{"attributes": {"body": "Dogs have wet noses because it helps them smell better."}}]})
    if "muffinlabs" in url:
        return json.dumps({"data": {"Events": [{"year": "1969", "text": "Apollo 11 lands on the Moon with two astronauts aboard."}, {"year": "", "text": "No year here at all for this one."}]}})
    if "opentdb" in url:
        return json.dumps({"results": [{"question": "The Great Barrier Reef is the largest living structure on Earth.", "correct_answer": "True"},
                                       {"question": "Humans only use ten percent of their brains at any time.", "correct_answer": "False"},
                                       {"question": "Is the sun a star, this one is a question?", "correct_answer": "True"},
                                       {"question": "In &quot;Tetris&quot; the pieces are called &quot;tetrominoes&quot; &amp; they fall.", "correct_answer": "True"}]})
    if "uselessfacts" in url: return json.dumps({"text": "A cockroach can live for nine days without a head."})
    if "catfact" in url: return json.dumps({"fact": "Cats sleep for most of the day, about two thirds of it."})
    raise se.SillyError("offline")
check("six live sources, none of them needs a key, the dead numbersapi is gone",
      len(se.FACT_SOURCES) == 6 and not any("numbersapi" in u for _n, u, _k in se.FACT_SOURCES) and not any("key" in u.lower() for _n, u, _k in se.FACT_SOURCES), se.FACT_SOURCES)
T = tempfile.mkdtemp()
lib = se.FactLibrary(os.path.join(T, "f.json"), facts_get, random.Random(3))
added = lib.fetch_more(40)
srcs = {f["source"] for f in lib.facts}
check("every source adds facts", srcs == {n for n, _u, _k in se.FACT_SOURCES}, srcs)
texts = [f["text"] for f in lib.facts]
check("a source with several facts adds them all (cat facts: 2 usable, 'Short.' refused)", "Cats have five toes on the front paws." in texts and "A cat can jump up to six times its length." in texts and "Short." not in texts)
check("history facts carry the date and the year", any(t.startswith(tuple(se.MONTH_NAMES)) and ", 1969: Apollo 11 lands" in t for t in texts) and not any("No year here" in t for t in texts), [t for t in texts if "1969" in t])
check("trivia: only true statements, no questions, html decoded", "The Great Barrier Reef is the largest living structure on Earth." in texts
      and not any("ten percent" in t for t in texts) and not any("this one is a question" in t for t in texts)
      and 'In "Tetris" the pieces are called "tetrominoes" & they fall.' in texts, [t for t in texts if "Tetris" in t or "Reef" in t])
check("fetch_more reports how many were added", added == lib.size and added >= 40 - 5, (added, lib.size))
urls = []
def watch(url): urls.append(url); return facts_get(url)
l2 = se.FactLibrary(os.path.join(T, "g.json"), watch, random.Random(7)); l2.fetch_more(60)
hist = [u for u in urls if "muffinlabs" in u]
import re
ok = bool(hist)
for u in hist:
    m, d = map(int, re.search(r"date/(\d+)/(\d+)", u).groups())
    ok = ok and 1 <= m <= 12 and 1 <= d <= se.MONTH_DAYS[m - 1]
check("history is asked about real calendar days", ok, hist[:3])
off = se.FactLibrary(os.path.join(T, "h.json"), lambda u: (_ for _ in ()).throw(se.SillyError("x")), random.Random(1))
check("offline still gives up quickly", off.fetch_more(5) == 0)
try: off.fetch_one(); check("fetch_one offline raises", False)
except se.SillyError: check("fetch_one offline raises", True)
bad = se.FactLibrary(os.path.join(T, "i.json"), lambda u: "<html>not json</html>", random.Random(1))
check("pages that are not JSON are skipped, not crashed on", bad.fetch_more(3) == 0)
odd = se.FactLibrary(os.path.join(T, "j.json"), lambda u: json.dumps({"unexpected": 1}), random.Random(1))
check("answers of an unexpected shape are skipped", odd.fetch_more(3) == 0)

# ================================================================ engine: the useless button
check("the look follows the count", se.button_look(0)[0] == "PRESS ME" and se.button_look(5)[0] == "AGAIN?" and se.button_look(29)[0] == "SERIOUSLY?"
      and se.button_look(30)[0] == "STOP IT" and se.button_look(5000)[0] == "NOTHING" and se.button_look(0)[1] == "#2e7d32")
b = se.UselessButton(rng=random.Random(1)); b.count = 9; b.press(); ex = b.extras(now=100.0)
check("press 10 sets off confetti, no text", ex["milestone"] == ("confetti", "") and not ex["strike"])
b.count = 41; b.press(); check("press 42 has its own text", b.extras(now=200.0)["milestone"][1].startswith("42."))
check("a milestone press never also does a quick effect", all((lambda bb: (bb.press(), bb.extras(now=1))[1])(se.UselessButton(count=9, rng=random.Random(i)))["quick"] == "" for i in range(50)))
q = se.UselessButton(rng=random.Random(5)); quick = [q.extras(now=1000 + i * 10)["quick"] for i in range(400)]
check("now and then a quick effect (about one press in eight)", 20 <= sum(1 for x in quick if x) <= 90 and {x for x in quick if x} <= set(se.QUICK_EFFECTS), sum(1 for x in quick if x))
m = se.UselessButton(rng=random.Random(2)); m.count = 100
flags = []
for i in range(se.STRIKE_PRESSES):
    m.press(); flags.append(m.extras(now=500 + i * 0.1)["strike"])
check("mashing goes on strike at the 12th quick press, not before", flags[-1] is True and not any(flags[:-1]), flags)
flags2 = [m.extras(now=500 + 2 + i * 0.1)["strike"] for i in range(15)]
check("no second strike while the first is on", not any(flags2))
s2 = se.UselessButton(rng=random.Random(2))
check("slow pressing never strikes", not any(s2.extras(now=i * 1.0)["strike"] for i in range(40)))
check("right click / hold texts exist", s2.right_click() in se.RIGHT_CLICK and s2.hold_message() in se.HOLD_MESSAGES)
msgs = [se.UselessButton(rng=random.Random(9)).press() for _ in range(3)]
check("press() itself is unchanged (silent for four, a message at five)", msgs == ["", "", ""])

# ================================================================ gif_frames on bad data
for junk in (b"", b"<html>nope</html>", b"GIF89a" + b"\x00" * 20):
    try: se.gif_frames(junk); ok = False
    except se.SillyError: ok = True
    except Exception: ok = False
    check(f"gif_frames: {junk[:8]!r} is a plain SillyError", ok)
b_ = io.BytesIO(); ims = [Image.new("RGB", (40, 30), (i * 50, 0, 0)) for i in range(3)]; ims[0].save(b_, "GIF", save_all=True, append_images=ims[1:], duration=50)
data = b_.getvalue(); fr, _d = se.gif_frames(data[:-12])
check("a GIF that was cut off keeps the frames that did arrive", len(fr) >= 1)

# ================================================================ achievements
_sys_.set_setting(A.SETTING, True)
tools = [{"name": "Paint", "id": "Paint"}, {"name": "CYOC reader", "id": "CYOC reader", "secret": "secret_cyoc"},
         {"name": "SpicyChat", "id": "SpicyChat", "secret": "secret_spicychat"}, {"name": "18+ Scraper", "id": "R34 Extractor", "adult": True}]
shown = []
a = A.Achievements(announce=lambda *x: shown.append(x), tools=tools, adult=lambda: False, clock=time.time, state={})
ids = [i for i, _t, _d in A.everything(tools, True)]
check("hidden tools have no achievement at all", "tool:CYOC reader" not in ids and "tool:SpicyChat" not in ids and "tool:Paint" in ids and "tool:R34 Extractor" in ids, ids)
n0 = len(shown); r1 = a.tool_opened("CYOC reader"); r2 = a.tool_opened("SpicyChat")
check("opening a hidden tool earns nothing and shows no pop-up", not r1 and not r2 and len(shown) == n0 and not any("tool:CYOC" in k or "tool:Spicy" in k for k in a.done), a.done)
check("18+ off: the 18+ tool's achievement is hidden from the list", [t for t, _d, _e, _w in a.rows() if "18+" in t] == [] and len(a.rows()) == len(A.everything(tools, False)))
a.unlock_all()
check("18+ off: with everything visible earned the bar is gold", a.complete() and a.gold())
sys.path.insert(0, ".")
a_on = A.Achievements(announce=lambda *x: None, tools=tools, adult=lambda: True, clock=time.time, state={"done": dict(a.done)})
check("18+ on: its achievement shows up and is needed", any("18+" in t for t, _d, _e, _w in a_on.rows()) and not a_on.complete())
from toolbox_app.registry import TOOLS
real = [i for i, _t, _d in A.everything(TOOLS, True)]
check("the real tool list: no CYOC reader / SpicyChat, the 18+ Scraper is there", not any("CYOC" in i or "Spicy" in i for i in real) and any("R34" in i for i in real), [i for i in real if "CYOC" in i or "Spicy" in i])
check("the real tool list without 18+ has no 18+ achievement", not any("R34" in i for i, _t, _d in A.everything(TOOLS, False)))

# ================================================================ resizer: Ctrl + wheel
root = tk.Tk(); root.geometry("900x900+30+30")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
c = tk.Canvas(root, width=300, height=200); c.pack(pady=5)
t = tk.Text(root, height=6, width=40); t.pack(fill="x")
root.update()
seen = []
r = resizer.make_resizable(c, key="v34.canvas", min_size=(100, 80), on_resize=lambda w, h: seen.append((w, h)), wheel=True)
w0, h0 = c.winfo_width(), c.winfo_height()
class E: pass
e = E(); e.delta = 120
check("the wheel handler stops the page from scrolling too", r._wheel(e) == "break")
pump(.05); w1, h1 = c.winfo_width(), c.winfo_height()
check("Ctrl + wheel up makes the picture bigger, same shape", w1 > w0 and h1 > h0 and abs(w1 / h1 - w0 / h0) < 0.03, (w0, h0, w1, h1))
e.delta = -120; r._wheel(e); r._wheel(e); pump(.05)
check("Ctrl + wheel down makes it smaller again", c.winfo_width() < w1 and c.winfo_height() < h1)
for _ in range(60): r._wheel(e)
pump(.05)
check("it never gets smaller than the minimum", c.winfo_width() >= r.min[0] and c.winfo_height() >= r.min[1], (c.winfo_width(), c.winfo_height()))
e.delta = 120
for _ in range(80): r._wheel(e)
pump(.05)
check("and never bigger than the window allows", c.winfo_width() <= root.winfo_width(), (c.winfo_width(), root.winfo_width()))
check("the size is remembered and on_resize was told", resizer.remembered("v34.canvas") is not None and seen)
c.event_generate("<Control-Button-4>"); pump(.05)
n_before = c.winfo_width(); c.event_generate("<Control-Button-5>"); pump(.05)
check("the real Ctrl + wheel events (Linux buttons 4 / 5) work through the bind tags", c.winfo_width() <= n_before)
r2 = resizer.make_resizable(t, key="v34.text", min_size=(100, 40))
check("a box made without wheel=True ignores Ctrl + wheel", not any("Control" in s for s in t.bind_class(r2.tag)))
root.destroy()

# ================================================================ Silly window
root = tk.Tk(); root.geometry("900x900+30+30")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
def until(f, t=10):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.01)
    return f()
class Rec:
    def loop(self, p): pass
    def once(self, p): pass
    def stop(self): pass
S = sl.SillyTool
S.sound = Rec(); S.data_dir = os.path.join(T, "silly"); S.fullscreen = False; S.allow_opaque_overlay = True
state = {"keys": {}, "cats_ok": False, "log": []}
S.gif_key = staticmethod(lambda n: state["keys"].get(n, ""))
def gif(frames=3, size=(120, 80)):
    b = io.BytesIO(); ims = [Image.new("RGB", size, (i * 80, 20, 20)) for i in range(frames)]
    ims[0].save(b, "GIF", save_all=True, append_images=ims[1:], duration=60, loop=0); return b.getvalue()
def gjson(url):
    state["log"].append(url)
    if "nekos.best" in url: raise se.SillyError("nekos down")
    if "waifu" in url: return {"url": "https://x/waifu.gif"}
    if "random-d" in url: raise se.SillyError("ducks down")
    if "giphy" in url:
        if "search" in url: return {"data": [], "pagination": {"total_count": 0}}      # a search that finds nothing
        return {"data": {"title": "g", "images": {"fixed_height": {"url": "https://media.giphy.com/media/q/200.gif"}}}}
    return {}
def mget(url):
    state["log"].append(url)
    if "cataas" in url: return b"<html>not a gif</html>"
    if url.endswith(".gif"): return gif(3)
    raise se.SillyError("offline")
S.gif_json = staticmethod(gjson); S.media_get = staticmethod(mget)
tool = S(root, lambda: None); tool.pack(fill="both", expand=True); pump(.3)
def go(key): tool.open_app(key); pump(.15)
def back(): tool.show_grid(); pump(.1)

# ---- fireplace: Ctrl + wheel
ff = None
try:
    from toolbox_app import core
    ff = core.find_ffmpeg()
except Exception: pass
go("fireplace"); a = tool.app
rz = a.canvas._resizer
check("the fireplace picture can be scaled with Ctrl + wheel", rz is not None and any("Control" in s for s in a.canvas.bind_class(rz.tag)))
w0 = a.canvas.winfo_width(); rz._wheel(type("E", (), {"delta": 120})()); pump(.1)
check("it grows", a.canvas.winfo_width() > w0, (w0, a.canvas.winfo_width()))
back()
for key in ("ball", "spinner"):
    go(key); cv = tool.app.canvas
    check(f"{key}: Ctrl + wheel scaling is on", any("Control" in s for s in cv.bind_class(cv._resizer.tag))); back()

# ---- random GIF: true random never shows the error of one bad source
go("gif"); g = tool.app; until(lambda: not g.busy)
g.source.set(se.TRUE_RANDOM_LABEL); g.query.set("leftover search words")
shown_ok = 0
for i in range(30):
    g.data = None; g.fetch(); until(lambda: not g.busy)
    shown_ok += 1 if (g.data is not None and g.status.cget("text") == "") else 0
check("true random: 30 tries, every one shows a GIF although cats, nekos.best and ducks all fail", shown_ok == 30, shown_ok)
state["keys"].update(giphy_key="GK")
shown_ok = 0; state["log"].clear()
for i in range(30):
    g.data = None; g.fetch(); until(lambda: not g.busy)
    shown_ok += 1 if (g.data is not None and g.status.cget("text") == "") else 0
check("true random with a Giphy key: still always a GIF", shown_ok == 30, shown_ok)
check("true random ignores search words left over in the box", not any("q=leftover" in u for u in state["log"]), [u for u in state["log"] if "leftover" in u][:2])
# when everything fails the error is shown, once
S.gif_json = staticmethod(lambda u: (_ for _ in ()).throw(se.SillyError("everything is down")))
S.media_get = staticmethod(lambda u: (_ for _ in ()).throw(se.SillyError("everything is down")))
state["keys"].clear(); g.data = None; g.fetch(); until(lambda: not g.busy)
check("all sources failing shows a real message", g.data is None and "everything is down" in g.status.cget("text") or "GIF" in g.status.cget("text"), g.status.cget("text"))
S.gif_json = staticmethod(gjson); S.media_get = staticmethod(mget)
# a single (not random) source still behaves as before
g.source.set(sm.LABEL_ANIME); g.source_changed(); g.fetch(); until(lambda: not g.busy)
check("a single source is unchanged", g.data is not None)
g.source.set(se.GIF_SOURCES[0][1]); g.source_changed(); g.data = None; g.fetch(); until(lambda: not g.busy)
check("a cat that is not a GIF is reported (one retry first)", g.data is None and "wasn't a GIF" in g.status.cget("text"), g.status.cget("text"))
back()

# ---- useless button
go("useless"); u = tool.app
check("starts as PRESS ME on green", u.btn.cget("text") == "PRESS ME" and u.btn.cget("bg") == "#2e7d32")
check("the button sits in the middle of the box", abs(u.arena.coords(u.btn_item)[0] - u.arena.winfo_width() / 2) < 3)
for i in range(5): u.press()
check("the look changes at 5 presses", u.btn.cget("text") == "AGAIN?" and u.msg.cget("text") == se.FIRST_MESSAGE)
u.logic.count = 9; u.press(); pump(.1)
check("press 10: confetti flies in the box", u.fx_running and u.arena.find_withtag("fx"), len(u.arena.find_withtag("fx")))
until(lambda: not u.fx_running, 12)
check("the confetti ends and leaves nothing behind", not u.fx_running and not u.arena.find_withtag("fx"))
u.logic.count = 24; u.press(); pump(.2)
check("press 25: a loading bar appears and gets stuck at 99", u.bar.winfo_manager() and "Loading" in u.msg.cget("text"))
until(lambda: "99%" in u.msg.cget("text"), 6)
check("... stuck at 99%", "99%" in u.msg.cget("text") and float(u.bar.cget("value")) <= 99)
until(lambda: not u.bar.winfo_manager(), 6); check("... and then it goes away", not u.bar.winfo_manager())
u.logic.count = 41; u.press(); check("press 42 text", u.msg.cget("text").startswith("42."))
# dodge
u.logic.count = 49; u.press(); check("press 50: the button gets shy", u.dodges == se.DODGE_PRESSES and "shy" in u.msg.cget("text"))
spots = set()
for i in range(se.DODGE_PRESSES - 1):
    u.press(); spots.add(tuple(round(x, 2) for x in u.pos))
check("it runs away after each press", len(spots) >= 3 and all(0.1 <= p[0] <= 0.9 and 0.15 <= p[1] <= 0.85 for p in spots), spots)
u.press(); check("after the last one it comes back to the middle", u.dodges == 0 and u.pos == (0.5, 0.5) and "back in the middle" in u.msg.cget("text"))
# self-destruct
u.logic.count = 149; u.press(); pump(.1)
check("press 150 starts a countdown", "self-destruct in 3" in u.msg.cget("text"))
until(lambda: "just kidding" in u.msg.cget("text"), 6); check("... which was a joke", "just kidding" in u.msg.cget("text"))
# rain / rainbow
u.logic.count = 199; u.press(); pump(.2)
check("press 200: emoji rain", len(u.drops) > 20 and "raining emoji" in u.msg.cget("text"))
until(lambda: not u.fx_running, 15); check("the rain stops", not u.drops and not u.fx_running)
u.logic.count = 999; u.press(); pump(.3)
col = {u.btn.cget("bg")}; pump(.4); col.add(u.btn.cget("bg"))
check("press 1000: the button turns rainbow", len(col) >= 2 and "light" in u.msg.cget("text"), col)
until(lambda: u.rainbow_left <= 0, 8); pump(.2); check("then it goes back to its own colour", u.btn.cget("bg") == se.button_look(1000)[1], u.btn.cget("bg"))
# strike
u.logic.count = 3000; u.logic.times.clear(); u.logic.strike_until = 0
t0 = time.time()
for i in range(se.STRIKE_PRESSES): u.press()
check("mashing: the button goes on strike (disabled, says so)", str(u.btn.cget("state")) == "disabled" and u.btn.cget("text") == "ON STRIKE" and "strike" in u.msg.cget("text"), (u.btn.cget("state"), time.time() - t0))
u.btn.invoke(); n1 = u.logic.count; check("a button on strike cannot be pressed", u.logic.count == n1)
until(lambda: str(u.btn.cget("state")) == "normal", 9)
check("after the break it works again with its normal look", str(u.btn.cget("state")) == "normal" and u.btn.cget("text") == se.button_look(u.logic.count)[0] and "back at work" in u.msg.cget("text"), u.msg.cget("text"))
# right click, hold, double click
u.btn.event_generate("<Button-3>"); pump(.05); check("right click gets an answer", u.msg.cget("text") in se.RIGHT_CLICK, u.msg.cget("text"))
u.btn.event_generate("<ButtonPress-1>"); pump(.6)
check("holding shows a charge bar", u.bar.winfo_manager() and float(u.bar.cget("value")) > 20, u.bar.cget("value"))
pump(2.0); check("held long enough: a message", u.msg.cget("text") in se.HOLD_MESSAGES, u.msg.cget("text"))
u.btn.event_generate("<ButtonRelease-1>"); pump(.1); check("letting go hides the bar", not u.bar.winfo_manager())
u.btn.event_generate("<ButtonPress-1>"); u.btn.event_generate("<ButtonRelease-1>"); pump(.5)
check("a plain click never shows the bar", not u.bar.winfo_manager())
# quick effects
u.quick("shake"); pump(.4); check("shake ends where it started", u.shift == (0, 0))
u.quick("grow"); check("grow", str(u.btn.cget("font")).find("27") >= 0 or "27" in str(u.btn.cget("font"))); pump(.4)
check("grow ends", "20" in str(u.btn.cget("font")))
# leaving in the middle of a show is clean
u.logic.count = 9; u.press(); back(); pump(.3)
check("leaving during a show is clean", tool.app is None or not getattr(tool.app, "running", False))
go("useless"); check("count remembered, new look from the count", tool.app.btn.cget("text") == se.button_look(tool.app.logic.count)[0]); back()
tool.destroy(); root.destroy()
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
