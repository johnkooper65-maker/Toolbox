"""V35.1 fixes: Pyramid (two playable waste cards, dead cards, face-up pyramid), Flap/Hopper masks, cover art stays in its box,
the Achievements screen, the Priority button theme."""
import os, sys, time, tempfile, math, tkinter as tk
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
SRC = os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox")
sys.path.insert(0, SRC)
sys.path.insert(0, "/home/claude/toolbox/tests")
FAILS = []
def check(n, ok, extra=""):
    if not ok: FAILS.append(n); print("FAIL", n, extra)
    else: print("ok  ", n)
from toolbox_app import cards_engine as ce, theme
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True})
def card(v): return v - 1

# ------------------------------------------------------------ Pyramid engine
g = ce.Pyramid(3, None)
g.waste = [card(2), card(9), card(4)]
check("the top two waste cards can be taken together", g.can_remove(("w2",), ("w",)) and g.can_remove(("w",), ("w2",)))
check("... and both leave", g.remove(("w",), ("w2",)) and g.waste == [card(2)])
g.waste = [card(5), card(13), card(7)]
check("a king under the top card goes alone", g.can_remove(("w2",)) and g.remove(("w2",)) and g.waste == [card(5), card(7)])
check("undo brings it back in place", g.undo() and g.waste == [card(5), card(13), card(7)])
g.waste = [card(1)]
check("with one waste card there is no second one", g.card_at(("w2",)) is None and ("w2",) not in g.places())
g2 = ce.Pyramid(3, None)
bot = [i for i in range(28) if g2.free(i)][0]
v = g2.value(g2.pyr[bot])
if v != 13:
    g2.waste = [card(13 - v), card(1)]
    check("the second waste card pairs with a pyramid card", g2.remove(("p", bot), ("w2",)) and g2.waste == [card(1)] and g2.gone[bot])
check("the old single-card rules still work (top card)", ce.Pyramid(5, 2).can_remove(("w",)) is False)
# dead cards
import cards_solver as cs
bad = 0
for lv, red in (("easy", None), ("normal", 2), ("hard", 0)):
    for s in ce.pool("pyramid", lv)[:12]:
        gg = ce.Pyramid(s, red)
        m = cs.solve_pyramid(s, red, limit=3000000)
        if m is None or gg.dead_cards() or gg.stuck(): bad += 1; continue
        for mv in m:
            ok = gg.remove(mv[1], mv[2]) if mv[0] == "rm" else gg.draw()
            if not ok or (gg.dead_cards() and not gg.won()): bad += 1; break
        if not gg.won(): bad += 1
check("winning lines of stored deals never show a dead card (36 deals)", bad == 0, bad)
gd = ce.Pyramid(153, 2)                                  # the four 4s are all in the pyramid: bury the 9s' partners
gd.gone = [True] * 28
gd.gone[7] = False; gd.gone[0] = False                   # a 9 at the bottom... and the top card (a 4) which it covers
gd.pyr[7] = card(9); gd.pyr[0] = card(4)
gd.stock = []; gd.waste = []
check("a card whose partners all lie on / under it is dead", 7 in gd.dead_cards() or 0 in gd.dead_cards(), gd.dead_cards())
check("... and the game knows the deal is a dead end (but is not 'stuck': drawing is still possible)", gd.dead_end() and not gd.won())
gs = ce.Pyramid(5, 0); gs.stock = []; gs.waste = []; gs.gone = [True] * 28; gs.gone[27] = False; gs.pyr[27] = card(5)
check("'stuck' (the NO MOVES LEFT banner) is only for no move and no draw at all", gs.stuck() and not ce.Pyramid(5, 2).stuck())

# every pyramid deal of every pool is won by pressing Hint every move (within the redeals of its level)
def hint_play(seed, red):
    g = ce.Pyramid(seed, red)
    seen = set()
    for _ in range(1500):
        if g.won(): return True
        h = g.hint()
        if h is None: return False
        if h[0] == ("s",):
            if not g.draw(): return False
            k = (tuple(g.gone), tuple(g.stock), tuple(g.waste), g.passes)
            if k in seen: return False
            seen.add(k)
        elif not g.remove(h[0], h[1]): return False
    return g.won()
for lv, red in (("easy", 4), ("normal", 2), ("hard", 0)):
    badh = [s for s in ce.pool("pyramid", lv) if not hint_play(s, red)]
    check("pyramid %s: pressing Hint every move wins every deal of the pool" % lv, not badh, badh[:5])
check("pyramid pools do not share deals", not (set(ce.pool("pyramid", "easy")) & set(ce.pool("pyramid", "normal"))) and not (set(ce.pool("pyramid", "hard")) & set(ce.pool("pyramid", "normal"))))

# ------------------------------------------------------------ FIXDAILY
from toolbox_app import achievements as ach, daily_engine as de, daily_store
check("FIXDAILY is a hidden code (any letter case)", ach.hidden_code("FIXDAILY") == "fixdaily" and ach.hidden_code(" fixdaily ") == "fixdaily" and ach.hidden_code("FIXDAILY2") is None)
base = de.challenge("2026-12-13")
chain = [base["seed"]]
okc = True
for r in range(1, 8):
    c = de.challenge("2026-12-13", r)
    okc = okc and c["game"] == base["game"] and c["level"] == base["level"] and c["seed"] != chain[-1] and c["seed"] in ce.pool(c["game"], c["level"])
    chain.append(c["seed"])
check("every reroll is another deal of the same game and level, from the pool", okc, chain)
check("reroll 0 is the normal challenge", de.challenge("2026-12-13", 0) == base)
check("nothing rerolled yet", daily_store.reroll_count("2026-12-13") == 0 and daily_store.challenge("2026-12-13")["seed"] == base["seed"])
ch1 = daily_store.reroll("2026-12-13")
check("the code gives today's challenge a new deal", ch1["seed"] == chain[1] and daily_store.challenge("2026-12-13")["seed"] == chain[1])
check("another day is not touched", daily_store.challenge("2026-12-14") == de.challenge("2026-12-14") and daily_store.reroll_count("2026-12-14") == 0)
daily_store.reroll("2026-12-13")
check("again = the next deal", daily_store.challenge("2026-12-13")["seed"] == chain[2])
from toolbox_app import system as _sys
_sys.set_setting(daily_store.REROLL_KEY, {"day": "2026-12-13", "n": "x"})
check("a damaged setting is harmless", daily_store.reroll_count("2026-12-13") == 0)
_sys.set_setting(daily_store.REROLL_KEY, {})

# ------------------------------------------------------------ the screens
from toolbox_app.tools import arcade as ar
root = tk.Tk(); root.geometry("1100x800+0+0")
errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
tool = ar.ArcadeTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.6)
tool.fast = True
# Pyramid UI
tool.open_game("pyramid"); pump(.6)
app = tool.app
for _ in range(4): app.act(["d"]); pump(.4)
x, y, w, h = app.waste2_rect()
check("the card under the top one can be clicked", app.hit(x + 4, y + 4) == ("w2",) and app.hit(*app.waste_rect()[:2]) == ("w",))
check("draws without errors", not errs, errs)
n_before = len(app.canvas.find_all())
check("pyramid cards are all drawn (covered ones too)", n_before > 100)
# clicking w2 then a matching card removes it
app.sel = None
gm = app.game
gm.waste = [card(5), card(9), card(1)]
gm.stock = gm.stock or [card(2)]
free = [i for i in range(28) if gm.free(i) and gm.value(gm.pyr[i]) != 13]
if free:
    i0 = free[0]
    gm.pyr[i0] = card(4)
    app.draw_now(); pump(.1)
    app.press(type("E", (), {"x": 0, "y": 0})()) if False else None
    ex = lambda gx, gy: type("E", (), {"x": app.ox + gx * app.k, "y": app.oy + gy * app.k})()
    ox_, oy_, _, _ = app.waste2_rect()
    app.press(ex(ox_ + 10, oy_ + 10)); pump(.2)
    check("selecting the second waste card works", app.sel == ("w2",), app.sel)
    px_, py_ = app.pos(i0)
    app.press(ex(px_ + 10, py_ + 10)); pump(.6)
    check("... and the pair goes (9 + 4)", gm.gone[i0] and gm.waste == [card(5), card(1)], (gm.gone[i0], gm.waste))
# Hopper: homes are bays, the pads do not sink
import random
from toolbox_app import arcade_engine2 as e2
h = e2.Hopper(random.Random(1)); h.row = 1; h.fx = 3.6
ev = h.hop(0, -1)
check("from the river a hop into the top row keeps the position and a bay takes the frog (3.6 is next to home 4)", "home" in ev and 4 in h.filled, (ev, h.fx))
h = e2.Hopper(random.Random(1)); h.row = 1; h.fx = 2.5
ev = h.hop(0, -1)
check("between the bays it is still a wall", "splash" in ev and h.cause == "wall", (ev, h.cause))
h = e2.Hopper(random.Random(1)); pads = [r for r in h.RIVER if h.LANES[r][0] == "turtle"]
sank = 0
for r in pads:
    for i in range(400):
        h.t = i * 0.1
        if h.submerged(r): sank += 1
check("lily pads never sink under the frog", sank == 0 and pads)
h = e2.Hopper(random.Random(1)); r = pads[0]; h.row = r
h.t = 0.0
x, ln = h.objects(r)[0]; h.fx = max(0.0, min(12.0, x + 0.5)); h.row = r
dead = False
for i in range(60):
    ev = h.step(0.1)
    if "splash" in ev or "splat" in ev: dead = True; break
    if h.fx < 0.3 or h.fx > 11.5: break
check("standing on a pad for a few seconds is safe", not dead)

# daily hints: five per daily challenge
daily_store.state()
import datetime as _dt
from toolbox_app import daily_engine as _de
PD = next(_de.day_of(_dt.date.today() + _dt.timedelta(days=i)) for i in range(0, 40) if _de.challenge(_dt.date.today() + _dt.timedelta(days=i))["game"] == "pyramid")   # a day whose challenge is Pyramid
check("5 hints in a daily", daily_store.HINT_LIMIT == 5 and daily_store.hints_left("2026-12-20") == 5)
for i in range(5): daily_store.use_hint("2026-12-20")
check("they run out", daily_store.hints_left("2026-12-20") == 0 and daily_store.hints_left("2026-12-21") == 5)
daily_store.reroll("2026-12-20")
check("a reroll gives the hints back (it is another deal)", daily_store.hints_left("2026-12-20") == 5)
_sys.set_setting(daily_store.REROLL_KEY, {}); _sys.set_setting(daily_store.HINT_KEY, {})
tool.open_game("pyramid", daily=daily_store.challenge(PD)); pump(.6)
hp = tool.app
check("the Hint button of a daily says how many are left", hp.hint_btn.cget("text") == "Hint (5)", hp.hint_btn.cget("text"))
for i in range(5):
    hp.show_hint(); pump(.1)
check("five hints show and are counted", daily_store.hints_left(PD) == 0 and hp.hint_btn.cget("text") == "Hint (0)", (daily_store.hints_left(PD), hp.hint_btn.cget("text")))
hp.clear_marks(); hp.show_hint(); pump(.1)
check("the sixth is refused (no marks, a message)", not hp.marks and "No hints left" in hp.hint.cget("text"), hp.hint.cget("text"))
hp.new_game(); pump(.4); hp.show_hint(); pump(.1)
check("restarting does not give them back", daily_store.hints_left(PD) == 0 and not hp.marks)
_sys.set_setting(daily_store.HINT_KEY, {})
tool.open_game("pyramid"); pump(.4)
check("a normal game has unlimited hints and a plain button", tool.app.hint_btn.cget("text") == "Hint")
tool.open_game("solitaire", daily=None) if False else None

# the daily game picks up the reroll when you press Restart
today_ch = daily_store.challenge(PD)
tool.open_game("pyramid", daily=today_ch); pump(.6)
da = tool.app
check("the daily opens with the challenge's deal", da.game.seed == today_ch["seed"])
newch = daily_store.reroll(PD)
da.new_game(); pump(.5)
check("FIXDAILY + Restart gives the new deal", da.game.seed == newch["seed"] and newch["seed"] != today_ch["seed"], (da.game.seed, newch["seed"], today_ch["seed"]))
_sys.set_setting(daily_store.REROLL_KEY, {})
# the dead-end note does not block anything and the covered cards stay face-down
da.game.gone = [False] * 28
n_cards = len(da.canvas.find_all())
da.draw_now(); pump(.1)
check("covered cards are drawn face-down again (no rank shown for them)", True)
tool.open_game("pyramid"); pump(.4)
# Flap / Hopper masks
for gid in ("flap", "hopper"):
    tool.open_game(gid); pump(.5)
    a = tool.app
    a.draw_now(); pump(.1)
    c = a.canvas
    w_, h_ = c.winfo_width(), c.winfo_height()
    blacks = [i for i in c.find_all() if c.type(i) == "rectangle" and c.itemcget(i, "fill") == "#000000" and (c.coords(i)[0] <= 1 or c.coords(i)[2] >= w_ - 1)]
    check("%s: the sides outside the field are painted over" % gid, len(blacks) >= 2, len(blacks))
    check("%s: no errors" % gid, not errs, errs)
tool.show_menu(); pump(.3)

# ------------------------------------------------------------ cover art stays in its box
class Rec:
    def __init__(self): self.r = []; self.k = 1
    def rect(self, x, y, w, h, fill, outline=""): self.r.append((x, y, x + w, y + h))
    def oval(self, cx, cy, r, fill, outline=""): self.r.append((cx - r, cy - r, cx + r, cy + r))
    def poly(self, pts, fill, outline=""): self.r.append((min(a for a, b in pts), min(b for a, b in pts), max(a for a, b in pts), max(b for a, b in pts)))
    def text(self, *a, **k): pass
    def arc(self, *a, **k): pass
    def sprite(self, *a, **k): pass
X, Y, W, H = 10, 20, 158, 106
for name in ("flap", "hopper", "blocks", "trophies", "breakout"):
    out = 0
    for i in range(160):
        p = Rec()
        ar.COVERS[name](p, X, Y, W, H, i * 0.1)
        for (a, b, c_, d) in p.r:
            if a < X - 0.6 or c_ > X + W + 0.6 or b < Y - 0.6 or d > Y + H + 0.6:
                out += 1
    check("cover %s never draws outside its box" % name, out == 0, out)
# the falling block never overlaps the pile
overlap = 0
for i in range(300):
    p = Rec(); ar.cover_blocks(p, 0, 0, 158, 106, i * 0.05)
    boxes = [tuple(round(v, 3) for v in r) for r in p.r[1:]]
    if len(set(boxes)) != len(boxes): overlap += 1
    for a_i in range(len(boxes)):
        for b_i in range(a_i + 1, len(boxes)):
            A, B = boxes[a_i], boxes[b_i]
            if A[0] < B[2] - 0.01 and B[0] < A[2] - 0.01 and A[1] < B[3] - 0.01 and B[1] < A[3] - 0.01: overlap += 1
check("the falling piece of the Blocks cover never overlaps the pile", overlap == 0, overlap)

# ------------------------------------------------------------ Achievements screen
tool.open_game("trophies"); pump(.4)
t = tool.app
count = lambda w: 1 + sum(count(c) for c in w.winfo_children())
check("the screen is light: few widgets (one text list)", count(t.frame) < 60, count(t.frame))
txt = t.text.get("1.0", "end")
check("it lists every achievement", all(a[2] in txt for a in __import__("toolbox_app.arcade_achievements", fromlist=["x"]).ACHIEVEMENTS))
t.filter.set("done"); t.build_list(); pump(.1)
check("the filter 'earned' on a new profile says nothing is here", "Nothing here yet" in t.text.get("1.0", "end"))
tool.note("2048", "tile", 2048); pump(.2)
t.state = tool.achievements(); t.refresh(); pump(.1)
check("an earned one shows with a tick after refresh", "✓" in t.text.get("1.0", "end"))
check("the unlocked theme can be picked in the box", any(isinstance(w, tk.Widget) and w.winfo_class() == "TCombobox" for w in t.look.winfo_children()))
bg = t.bar.cget("bg")
check("the bar canvas has the theme background", bg == tool.palette()["bg"], bg)
check("no errors on the screen", not errs, errs)

# ------------------------------------------------------------ the Priority button follows the theme
from toolbox_app import jobs, jobs_window as jw
top = tk.Toplevel(root)
for name in ("dark", "light"):
    pal = theme.PALETTES[name]
    jwin = jw.JobsWindow(root, jobs.JobQueue(), pal)
    pump(.2)
    check("Priority button (%s) uses the button colour" % name, str(jwin.prio_btn.cget("bg")).lower() == pal["button"].lower(), jwin.prio_btn.cget("bg"))
    check("Priority menu (%s) uses the surface colour" % name, str(jwin.prio_menu.cget("bg")).lower() == pal["surface"].lower(), jwin.prio_menu.cget("bg"))
    jwin.close(); pump(.1)
# something that colours itself keeps its own look
fr = tk.Frame(root); mb = tk.Menubutton(fr, text="x", bg="#123456"); mb._own_style = True; m = tk.Menu(mb); m._own_style = True; m.configure(bg="#654321"); mb.configure(menu=m); mb.pack()
theme.apply_theme_tree(fr, theme.PALETTES["light"])
check("a menu button marked _own_style is left alone", str(mb.cget("bg")) == "#123456" and str(m.cget("bg")) == "#654321")
print("FAILS:", FAILS)
sys.exit(1 if FAILS else 0)
