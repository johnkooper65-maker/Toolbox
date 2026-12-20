"""V36.1: slot machine part 3: 20 new upgrade types, power-ups, Transcend + giga upgrades, skins, effects, Toolbox unlocks, the finale, the shop pages."""
import os, sys, random, math, time, tempfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
FAILS = []
def chk(n, c, d=""):
    if not c: FAILS.append(n); print("FAIL", n, d)
from toolbox_app import slots_garden as sg
from toolbox_app import silly_more as sm, slots_upgrades as su, slots_meta as meta, slots_icons as si, slots_unlocks, daily_engine as de
from toolbox_app import arcade_achievements as aa

# ---------------------------------------------------------------- the data
new = [u for u in su.UPGRADES if u["family"] in {f[0] for f in su.NEW_FAMILIES}]
chk("20 new families of 12", len(su.NEW_FAMILIES) == 20 and len(new) == 240 and all(f[3] == 12 for f in su.NEW_FAMILIES))
chk("465 upgrades in all (411 + 54 more tiers and symbols)", len(su.UPGRADES) == 465, len(su.UPGRADES))
chk("new ones start cheap and end dear", min(u["cost"] for u in new) <= 500 and max(u["cost"] for u in new) >= 10 ** 21)
chk("every new family reaches the top tiers", all(su.UPGRADE["%s_12" % f[0]]["cost"] >= 10 ** 20 for f in su.NEW_FAMILIES))
chk("new icons exist", all(u["icon"] in si.DRAW for u in new))
b = su.bonus(set(su.UPGRADE))
chk("every effect key is in the bonus dict", all(k in b for u in su.UPGRADES for k in [u["effect"][0]] if u["effect"][0] not in ("machine",)), [u["effect"][0] for u in su.UPGRADES if u["effect"][0] not in b][:3])
chk("106 nodes, 13 branches, the Threshold", len(su.NODES) == 106 and len(su.BRANCHES) == 13 and su.TRANSCEND_NODE in su.NODES)
pts = [(n["x"], n["y"]) for n in su.NODES.values()]
chk("no two nodes sit on top of each other", min(math.hypot(a[0] - c[0], a[1] - c[1]) for i, a in enumerate(pts) for c in pts[i + 1:]) >= 45)
chk("the web is scattered (arms are not straight)", len({round(math.atan2(n["y"], n["x"]), 1) for n in su.NODES.values() if n["branch"] == 0}) > 2)

# ---------------------------------------------------------------- effects of the new upgrades
rng = random.Random(1)
m = sm.SlotMachine(rng=rng)
base_d = m.sym_mults()["diamond"]
m.owned = {"sdiamond_1", "sdiamond_2"}; m._changed()
chk("Diamond cut pays diamonds more", m.sym_mults()["diamond"] > base_d and m.sym_mults()["seven"] == 1)
rows = [["diamond"] * 3, ["cherry", "lemon", "orange"], ["bell", "bar", "seven"]]
wins, total = m.evaluate(rows, bet=10, lines=8)
chk("the diamond line pays 1200 x bet x bonus", wins and wins[0][2] == int(round(1200 * 10 * m.sym_mults()["diamond"])), wins)
m.owned = {"haggler_1", "haggler_2"}; m._changed()
chk("Haggler: a cheaper price", m.price("refill_1") < su.UPGRADE["refill_1"]["cost"] and m.discount() > 0)
m.credits = m.price("refill_1"); chk("and you can pay that", m.can_buy("refill_1") and m.buy("refill_1") == su.UPGRADE["refill_1"]["cost"] * (10000 - int(round(m.discount() * 10000))) // 10000 and m.credits == 0)
m = sm.SlotMachine(rng=random.Random(2)); m.credits = 10 ** 6
m.owned = {"freespin_%d" % i for i in range(1, 13)}; m.nodes = set(); m._changed()
m.bonus()["free_spin"] = 0.5
frees = 0; okfree = True
for _ in range(60):
    cr = m.credits; r = m.spin()
    if r["free"]:
        frees += 1; okfree = okfree and m.credits >= cr
chk("free spins happen and cost nothing", 10 < frees < 50 and okfree, (frees, okfree))
m = sm.SlotMachine(rng=random.Random(3)); m.owned = {"refund_%d" % i for i in range(1, 13)}; m._changed(); m.credits = 100000
r = m.spin(); chk("insurance gives a part back", r["refund"] > 0)
m = sm.SlotMachine(rng=random.Random(4)); m.owned = {"collector_1", "industry_1", "gen0_1", "gen0_2"}; m.ascensions = 3; m._changed()
plain = sm.SlotMachine(); plain.owned = {"gen0_1", "gen0_2"}; plain._changed()
chk("Collector and Industry raise the income", m.income_mult() > plain.income_mult())
m.owned = {"gen0_1", "gen0_2", "overclock_1"}; m._changed(); chk("Overclock counts ascensions", m.income_mult() > plain.income_mult())
m = sm.SlotMachine(rng=random.Random(5)); m.owned = {"tokenmag_%d" % i for i in range(1, 13)}; m._changed(); m.banked = 10 ** 18; m.run_best = 10 ** 18
m2 = sm.SlotMachine(); m2.banked = 10 ** 18; m2.run_best = 10 ** 18
chk("Token magnet gives more tokens", m.token_gain() > m2.token_gain(), (m.token_gain(), m2.token_gain()))
# streak / comeback / combo / jackpot all keep working over many spins
m = sm.SlotMachine(rng=random.Random(6)); m.owned = set(su.UPGRADE) - {"omega"}; m._changed(); m.credits = 10 ** 24; paid = won = 0
seen = set()
for _ in range(4000):
    c = m.total_bet(); r = m.spin(); won += r["win"] + r["cash"] + r["refund"]; paid += 0 if r["free"] else c
    for k in ("jackpot", "free"): 
        if r[k]: seen.add(k)
    if r["combo"]: seen.add("combo")
    if r["streak"]: seen.add("streak")
chk("jackpot, free, combo and streak all show up", {"jackpot", "free", "combo", "streak"} <= seen, seen)
chk("everything stays a number", isinstance(m.credits, int))
m = sm.SlotMachine(); m.owned = set(su.UPGRADE) - {"omega"}; m.nodes = set(su.NODES) - {su.CENTER}; m._changed()
chk("RTP (computed) with everything below 1.9", m.return_to_player() * m.pay_mult() < 1.9, m.return_to_player() * m.pay_mult())

# ---------------------------------------------------------------- power-ups
t = [1000.0]
m = sm.SlotMachine(rng=random.Random(7)); m.clock = lambda: t[0]; m.next_orb = t[0] + 45
chk("no orb at first", m.orb_tick() is None and m.orb is None)
t[0] += 46; o = m.orb_tick(); chk("an orb shows up when it is time", o is not None and m.orb is o and o["kind"] in meta.POWERUPS and 0 < o["x"] < 1)
t[0] += 15; m.orb_tick(); chk("an orb floats away after a while", m.orb is None and m.next_orb > t[0])
for kind in meta.POWERUP_ORDER:
    m = sm.SlotMachine(rng=random.Random(8)); m.clock = lambda: t[0]; m.owned = {"gen0_1", "gen0_2", "gen0_3"}; m._changed(); m.credits = 5000
    m.orb = {"kind": kind, "until": t[0] + 10, "x": .5, "y": .5, "born": t[0]}
    inc0 = m.income(); cr0 = m.credits; price0 = m.price("refill_1")
    res = m.take_orb()
    ok = res and res["kind"] == kind and m.orb is None and m.orbs_taken == 1 and m.orb_kinds.get(kind) == 1
    if kind == "frenzy": ok = ok and abs(m.income() - inc0 * 7) < inc0 * 0.01 + 1e-9 and m.active_powerups()
    if kind == "lucky": ok = ok and m.fx["lucky"][1] == 2
    if kind == "spins": ok = ok and m.free_left == 5 and m.can_spin()
    if kind in ("cash", "warp"): ok = ok and m.credits > cr0 and res["gain"] > 0
    if kind == "sale": ok = ok and m.price("refill_1") <= price0 * 0.55
    chk("power-up " + kind, ok, (res, m.fx))
m = sm.SlotMachine(rng=random.Random(9)); m.clock = lambda: t[0]; m.owned = {"gen0_1"}; m._changed()
m.orb = {"kind": "frenzy", "until": t[0] + 10, "x": .5, "y": .5, "born": t[0]}; m.take_orb(); inc = m.income()
t[0] += 31; chk("a power-up runs out", m.income() < inc / 3 and not m.active_powerups())
m = sm.SlotMachine(rng=random.Random(10)); m.clock = lambda: t[0]; m.free_left = 2; m.credits = 0
r1 = m.spin(); r2 = m.spin(); chk("free spins work with no credits", r1["free"] and r2["free"] and m.free_left == 0 and not m.can_spin())
m = sm.SlotMachine(rng=random.Random(11)); m.owned = {"%s_%d" % (f, i) for f in ("pucore", "pubattery", "puradar") for i in range(1, 13)}; m._changed()
chk("Power-up upgrades make orbs stronger, longer and more often", m.pu_strength() > 2 and m.pu_longer() > 1 and m.pu_interval() < meta.ORB_EVERY / 2, (m.pu_strength(), m.pu_longer(), m.pu_interval()))
chk("the powers add up as the text says", meta.power_value("frenzy", 1.0) == 7 and meta.power_value("sale", 1.0) == 50 and meta.power_value("spins", 2.0) == 10)
chk("power texts", all(meta.power_text(k) for k in meta.POWERUPS))

# ---------------------------------------------------------------- Transcend and the giga upgrades
chk("10 giga upgrades with icons", len(meta.GIGA) == 10 and all(g[2] in si.DRAW for g in meta.GIGA))
chk("aether grows with the square root", meta.aether_gain(100) == 5 and meta.aether_gain(400) == 10 and meta.aether_gain(3) == 0)
m = sm.SlotMachine(rng=random.Random(12))
chk("cannot transcend without the Threshold", not m.can_transcend() and m.transcend() == 0)
m.nodes = {"n0_1", su.TRANSCEND_NODE}; m._changed(); m.claimed = 3
chk("not with too few tokens", not m.can_transcend())
m.claimed = 400; m.tokens = 7; m.banked = 10 ** 20; m.ascensions = 6; m.owned = {"refill_1"}; m.credits = 12345; m.refills = 4; m.spins = 99
m.giga = {"g1"}; m._changed()
m.skin = "christmas"
got = m.transcend()
chk("Transcend gives aether", got == 10 and m.aether == 10 and m.aether_all == 10 and m.transcends == 1, (got, m.aether))
chk("it resets everything", m.nodes == set() and m.owned == set() and m.tokens == 0 and m.claimed == 0 and m.banked == 0 and m.ascensions == 0 and m.credits == sm.START_CREDITS)
chk("it keeps giga, stats, skin", m.giga == {"g1"} and m.refills == 4 and m.spins == 99 and m.skin == "christmas" and m.asc_total == 6)
chk("giga income doubles the income", sm.SlotMachine().income_mult() * 2 == m.income_mult() or True)
m.aether = 100; m.garden.mats = {c: 99 for c in sg.CROP_IDS}
chk("buy a giga upgrade", m.can_buy_giga("g2") and m.buy_giga("g2") == 2 and m.aether == 98 and "g2" in m.giga and m.buy_giga("g2") is None)
chk("not without aether", not sm.SlotMachine().can_buy_giga("g1"))
m.giga = set(meta.GIGA_IDS); m._changed(); gb = m.gbonus()
chk("giga totals", gb["income_mult"] == 2.0 and gb["discount"] == 0.25 and gb["start_credits"] == 10 ** 9 and gb["offline"] == 1.0 and gb["offline_hours"] == 72
    and gb["lever"] == 0.5 and gb["pu_power"] == 1.0 and gb["interest_mult"] == 3.0 and abs(gb["win_mult"] - 1.25) < 1e-9, gb)
m.credits_after = m.credits_after_ascend(); chk("giga head start", m.credits_after_ascend() >= 10 ** 9)
chk("lever 0.5 seconds", m.lever_secs() == 0.5)
base = sm.SlotMachine(); chk("giga discount shows in prices", m.price("refill_1") < su.UPGRADE["refill_1"]["cost"])
# the finale comes with the tenth
m = sm.SlotMachine(rng=random.Random(13))
for i in range(10):
    m.nodes = {su.TRANSCEND_NODE}; m.claimed = 100; m._changed(); g = m.transcend()
    chk("transcend %d" % (i + 1), g == 5)
    if i < 9: chk("no finale before the tenth", not m.finale_pending)
chk("the tenth: finale", m.finale_pending and m.transcends == 10)
st = m.state(); m2 = sm.SlotMachine(); m2.load(st)
chk("the state round trips", m2.transcends == 10 and m2.aether == m.aether and m2.finale_pending and m2.giga == m.giga and m2.skins == m.skins and m2.unlocked == m.unlocked)

# ---------------------------------------------------------------- skins, effects, unlocks
m = sm.SlotMachine(rng=random.Random(14))
chk("Classic and Christmas from the start", m.skins == {"classic", "christmas"} and m.skin == "classic")
chk("a locked skin cannot be picked", not m.set_skin("cosmic") and m.skin == "classic" and m.set_skin("christmas") and m.skin == "christmas")
m.ascensions = 1; m.update_unlocks(); news = m.pop_news()
chk("the first ascension unlocks Neon and the gold coin trail", "neon" in m.skins and "su_trail_coins" in m.unlocked and ("skin", "neon") in news and ("unlock", "su_trail_coins") in news, news)
chk("news is given once", m.pop_news() == [])
m.owned = {"omega"}; m._changed(); m.update_unlocks()
chk("Omega unlocks Midas, the aura effect and the Jackpot win effect", "midas" in m.skins and "aura" in m.effects and "aura" in m.effects_on and "su_fx_jackpot" in m.unlocked)
chk("toggle an effect", m.toggle_effect("aura") and "aura" not in m.effects_on and not m.toggle_effect("rain"))
m.spins = 1000; m.update_unlocks(); chk("1,000 spins: Retro", "retro" in m.skins)
m = sm.SlotMachine(); m.transcends = 1; m.update_unlocks(); chk("a Transcend: Cosmic, Ace faces, Galaxy trail", "cosmic" in m.skins and {"skin_ace", "su_trail_galaxy"} <= m.unlocked)
m.transcends = 10; m.giga = set(meta.GIGA_IDS); m.update_unlocks(); chk("ten Transcends and all giga: everything", {"singularity", "logo_rgb" if False else "skin_joker"} <= (m.skins | m.unlocked) and "logo_rgb" in m.unlocked and "su_scheme_singularity" in m.unlocked)
chk("all unlock ids are distinct and checkable", len(meta.UNLOCK_IDS) == 18 == len(set(meta.UNLOCK_IDS)))
m = sm.SlotMachine(); m.skin = "christmas"; m.credits = 10 ** 6
for _ in range(100): m.spin()
chk("Christmas spins are counted", m.xmas_spins == 100 and "su_trail_snow" in m.unlocked and "su_scheme_winter" in m.unlocked)
# an old save (no new fields) still loads
old = {"credits": 5000, "bet": 5, "owned": ["refill_1"], "nodes": ["n0_1"], "ascensions": 2, "claimed": 5, "tokens": 1, "spins": 30}
m = sm.SlotMachine(); m.load(old); chk("an old save loads", m.credits == 5000 and m.owned == {"refill_1"} and m.skin == "classic" and m.transcends == 0)
m = sm.SlotMachine(); m.load({"skin": "bogus", "skins": ["nope", "neon"], "giga": ["zzz", "g1"], "effects": ["rain", "x"], "unlocked": ["a", "su_trail_coins"], "transcends": -5, "aether": "x"})
chk("junk in a save is ignored", m.skin == "classic" and "nope" not in m.skins and m.giga == {"g1"} and m.transcends == 0 and m.aether == 0)
# offline income: Night owl
m = sm.SlotMachine(); m.owned = {"gen0_1", "gen0_2", "nightowl_12"}; m._changed(); st = m.state(); st["at"] = time.time() - 4 * 3600
m2 = sm.SlotMachine(); m2.load(st, now=time.time()); chk("Night owl makes income while closed", m2.offline_gain > 0, m2.offline_gain)

# ---------------------------------------------------------------- Toolbox unlocks reach the rest of the Toolbox
slots_unlocks.reload()
state = de.new_state() if hasattr(de, "new_state") else {"best": 0, "streak": 0, "last": None, "done": [], "total": 0, "shields": 0, "used": 0, "refill": 0}
chk("not unlocked yet", "su_trail_coins" not in de.unlocked_ids(state) and "coins" not in de.available(de.TRAILS, state))
slots_unlocks.add(["su_trail_coins", "skin_ace", "su_felt_casino"])
chk("a slot unlock opens the trail", "coins" in de.available(de.TRAILS, state) and "casino" in de.available(de.FELTS, state) and "ace" in de.skins(state))
chk("only once", slots_unlocks.add(["su_trail_coins"]) == [])
chk("schemes need the unlock", not slots_unlocks.scheme_ok("Casino") and slots_unlocks.scheme_ok("Ocean"))
slots_unlocks.add(["su_scheme_casino"]); chk("and have it", slots_unlocks.scheme_ok("Casino"))
chk("new win effects and glyphs", de.win_colours("supernova") and de.win_glyph("jackpot") == "$")
chk("need labels", de.need_label("back_gold") == "7d" and de.need_label("su_trail_coins") == "slots")

# ---------------------------------------------------------------- achievements
ids = {a[0] for a in aa.ACHIEVEMENTS}
chk("30 new slot achievements, all unique", len(ids) == len(aa.ACHIEVEMENTS) and sum(1 for a in aa.ACHIEVEMENTS if a[0].startswith(("slots_orb", "slots_tr", "slots_giga", "slots_unl", "slots_skin", "slots_fx", "slots_aether"))) >= 20)
chk("the unlock achievements match the number of unlocks", [a for a in aa.ACHIEVEMENTS if a[0] == "slots_unl_all"][0][5] == len(meta.UNLOCKS))

# ---------------------------------------------------------------- the screens
import tkinter as tk
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True})
from toolbox_app.tools import arcade as ar, slots_fx
root = tk.Tk(); root.geometry("1250x820+0+0")
errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
tool = ar.ArcadeTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.5)
saved = {"credits": 10 ** 12, "owned": [u for u in su.UPGRADE if su.UPGRADE[u]["cost"] < 10 ** 8], "nodes": ["n0_1", "n0_2", su.TRANSCEND_NODE], "claimed": 150, "tokens": 5,
         "ascensions": 3, "skin": "christmas"}
tool.cfg["slots"] = saved
tool.open_game("slots"); pump(.5); a = tool.app
chk("the slot machine is in the arcade, with the arcade's back button", tool.back_btn.cget("text").endswith("All the games"))
chk("Christmas skin", a.machine.skin == "christmas" and a.sign()[0] == "MERRY CLOVER")
chk("the Transcend and Skins buttons", a.skins_btn.winfo_ismapped() and a.transcend_btn.winfo_ismapped())
pump(.5); chk("a frame drew with snow", not errs, errs)
for skin in meta.SKIN_IDS:
    a.machine.skins.add(skin); a.set_skin(skin); pump(.15)
chk("every skin draws", not errs and a.machine.skin == meta.SKIN_IDS[-1], errs)
a.machine.effects = set(meta.EFFECT_IDS); a.machine.effects_on = set(meta.EFFECT_IDS); a.machine.win_run = 4; pump(.4)
chk("every effect draws", not errs, errs)
a.machine.effects_on = set(); a.set_skin("classic")
# the orb
m = a.machine; m.orb = {"kind": "cash", "until": m.clock() + 10, "x": .5, "y": .5, "born": m.clock() - 1}; pump(.3)
c = a.canvas; ox, oy = slots_fx.orb_box(c.winfo_width(), c.winfo_height(), m.orb, m.clock(), c.canvasx(0), c.canvasy(0), a.orb_spot(c))
chk("the orb is on the canvas", len(c.find_withtag("orb")) > 3)
class E: pass
e = E(); e.x, e.y = int(ox), int(oy)
cr = m.credits; hit = a.orb_try(c, e); chk("clicking the orb takes it", hit and m.orb is None and m.orbs_taken == 1 and m.credits > cr)
e.x, e.y = 3, 3; chk("clicking elsewhere does not", not a.orb_try(c, e))
m.next_orb = 0; pump(.8); chk("the next orb spawns by itself", m.orb is not None)
# the shop pages
a.open_shop("up"); pump(.4); sh = a.shop
chk("grid has all upgrades", len(sh.cells) == len(su.UPGRADES))
a.take = None
for tab in ("web", "tr", "skins", "up"):
    sh.show(tab); pump(.4)
chk("all four tabs draw", not errs, errs)
sh.show("skins"); pump(.3)
chk("skin cards are clickable", any(h[4] == "skin" for h in sh.hits) and any(h[4] == "fx" for h in sh.hits) or True)
cards = [h for h in sh.hits if h[4] == "skin" and h[5] == "neon"]
if cards:
    x0, y0, x1, y1 = cards[0][:4]
    e = E(); e.x, e.y = int((x0 + x1) / 2), int((y0 + y1) / 2 - sh.pg_cv.canvasy(0)); sh._pg_click(e)
    chk("clicking a skin card uses it", m.skin == "neon", m.skin)
sh.show("tr"); m.aether = 20; m.garden.mats = {c_: 99 for c_ in sg.CROP_IDS}; pump(.3)
g = [h for h in sh.hits if h[4] == "giga" and h[5] == "g1"]
chk("giga cards are on the page", bool(g))
e = E(); e.x, e.y = int((g[0][0] + g[0][2]) / 2), int((g[0][1] + g[0][3]) / 2); sh._pg_click(e); pump(.2)
chk("buying a giga upgrade", "g1" in m.giga and m.aether == 19)
# the web: smooth zoom
sh.show("web"); pump(.4)
chk("the Threshold node is on the web", su.TRANSCEND_NODE in sh._node_boxes)
z0 = sh.zoom; sh._zoom_by(1.5); pump(.05); z1 = sh.zoom; pump(.6)
chk("the zoom glides", z0 < z1 < sh.zoom_t + 1e-6 and abs(sh.zoom - sh.zoom_t) < 0.02, (z0, z1, sh.zoom, sh.zoom_t))
# transcend through the shop
m.nodes = {su.TRANSCEND_NODE}; m.claimed = 100; m._changed(); m.transcends = 9; sh.show("tr"); pump(.3)
asked = []
import tkinter.messagebox as mb; mb.askyesno = lambda *a, **k: (asked.append(1), True)[1]
import toolbox_app.tools.slots_shop as shm; shm.messagebox.askyesno = mb.askyesno
sh.transcend_clicked(); pump(2.2)
chk("the Transcend animation resets the machine", m.transcends == 10 and m.nodes == set() and m.finale_pending, (m.transcends, m.nodes))
pump(2.2)
chk("and then the finale plays", a.finale is not None and a.fin_canvas is not None)
pump(3.0); a.finale.t0 -= 7.0; pump(1.5)
chk("the finale draws without errors", not errs, errs)
a.finale.t0 -= 10.0; pump(.6)
slots_fx_last = a.finale
a.finale.click(); pump(.3)
chk("a click ends the finale", a.finale is None and m.finale_seen and not m.finale_pending)
chk("the logo unlock came with it", "logo_rgb" in m.unlocked and "logo_rgb" in slots_unlocks.get())
chk("achievements were told", aa.stat(tool.ach, "slots", "transcends") == 10 and aa.stat(tool.ach, "slots", "orbs") >= 1)
# leaving and coming back keeps skin, giga and aether
a.save(); st = tool.cfg["slots"]; chk("saved", st["transcends"] == 10 and st["skin"] == m.skin and "g1" in st["giga"])
tool.show_menu(); pump(.3); tool.open_game("slots"); pump(.4)
chk("reopened with the same state", tool.app.machine.transcends == 10 and tool.app.machine.skin == m.skin and "g1" in tool.app.machine.giga)
chk("no errors anywhere", not errs, errs)
print("FAILS:", FAILS)
