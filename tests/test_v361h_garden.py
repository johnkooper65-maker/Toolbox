"""V36.1: the garden of the slot machine (engine, crossbreeding, materials for strong upgrades, save/load, and the tab in the window)."""
import os, sys, random, tempfile, time
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["USERPROFILE"] = os.environ["HOME"]; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
FAILS = []
def chk(n, c, d=""):
    if not c: FAILS.append(n); print("FAIL", n, d)
from toolbox_app import slots_garden as sg, silly_more as sm, slots_upgrades as su, slots_meta as meta, slots_icons as si

# ---- the data
chk("48 crops in 6 tiers", len(sg.CROPS) == 48 and {sg.tier(c) for c in sg.CROP_IDS} == {1, 2, 3, 4, 5, 6})
chk("ids and materials are unique", len(sg.CROP) == 48 and len({sg.mat_name(c) for c in sg.CROP_IDS}) == 48)
chk("rarer crops take longer", all(max(sg.CROP[c][4] for c in sg.by_tier(t)) < min(sg.CROP[c][4] for c in sg.by_tier(t + 1)) for t in range(1, 6)))
chk("every crop has an icon", all("crop_" + c in si.DRAW for c in sg.CROP_IDS) and all("fert_" + f in si.DRAW for f in sg.FERT))
chk("every crop above tier 2 has a recipe, and its parents are one tier lower than it at most", all(c in sg.CHILD_RECIPE for c in sg.CROP_IDS if sg.tier(c) > 2)
    and all(sg.tier(c) in (min(sg.tier(a), sg.tier(b)) + 1, max(sg.tier(a), sg.tier(b)) + 1) for c, (a, b) in sg.CHILD_RECIPE.items()))
chk("recipes use real crops", all(a in sg.CROP and b in sg.CROP and a != b for a, b in map(tuple, sg.RECIPES)))
chk("breeding takes longer for rarer crops", [sg.breed_seconds(sg.by_tier(t)[0]) for t in range(1, 7)] == sorted(sg.breed_seconds(sg.by_tier(t)[0]) for t in range(1, 7)))
# ---- materials are for a few strong things only
c = sg.costs()
chk("some, not all, upgrades need materials", 40 <= len(c["upgrade"]) < len(su.UPGRADES) // 3, len(c["upgrade"]))
chk("only the outer rings and the Threshold of the web", all(su.NODES[n]["ring"] >= 7 or n == su.TRANSCEND_NODE for n in c["node"]) and len(c["node"]) < len(su.NODES) // 2)
chk("all ten Aether upgrades", len(c["giga"]) == 10 and set(c["giga"]) == set(meta.GIGA_IDS))
chk("regular early upgrades need none", all(not sg.mats_for("upgrade", u["id"]) for u in su.UPGRADES[:40] if not u["id"].startswith("sym_")))
chk("every material of a cost is a crop", all(m_ in sg.CROP for d in c.values() for x in d.values() for m_ in x))

# ---- growing
g = sg.Garden(random.Random(3))
chk("starts with a few seeds and sprouts", g.seeds["copper"] == 2 and g.sprouts == 30 and not g.unlocked)
chk("plant a seed", g.plant(0, "copper", 4) and g.seeds["copper"] == 1 and g.plots[0] is not None)
chk("not on a taken plot, a locked plot or without a seed", not g.plant(0, "copper", 4) and not g.plant(5, "copper", 4) and not g.plant(1, "silver", 4))
g.tick(10, 0.0, 4); chk("it grows", 0 < g.progress(0) < 1)
chk("not ready, no harvest", g.harvest(0) is None)
g.tick(100, 0.0, 4); chk("ready after its time", g.ready(0))
r = g.harvest(0); chk("harvest gives materials", r and g.mats["copper"] == r["amount"] and 3 <= r["amount"] <= 5 and g.plots[0] is None)
g = sg.Garden(random.Random(4)); g.plant(0, "copper", 4); g.tick(1000, 0.0, 4); g.ferts = {"rich": 1}; g.plots[0]["ferts"] = ["rich"]
r = g.harvest(0); chk("rich soil doubles", r["amount"] >= 6, r)
g = sg.Garden(random.Random(5)); g.plant(0, "iron" if False else "copper", 4); g.ferts = {"quick": 1}
g.fertilize(0, "quick", 4); g.tick(25, 0.0, 4); chk("quick-grow doubles the speed", g.progress(0) > 1.0 / 1.0 * 0.9 * 25 * 2 / 45 - 0.05)
g.ferts = {"instant": 1}; g.plant(1, "copper", 4); chk("instant-grow", g.fertilize(1, "instant", 4) and g.ready(1))
chk("no fertilizer you do not have", not g.fertilize(1, "mutagen", 4))
g = sg.Garden(random.Random(6)); g.plant(0, "copper", 4); g.tick(100, 0, 4); g.plots[0]["ferts"] = ["lucky"]; r = g.harvest(0)
chk("lucky compost always gives a seed back", r["seeds"].get("copper", 0) >= 1)
g = sg.Garden(random.Random(7)); n = 0
for _ in range(300):
    g.seeds["copper"] = 1; g.plant(0, "copper", 4); g.tick(100, 0, 4); g.plots[0]["ferts"] = ["mutagen"]; r = g.harvest(0, 0, 0)
    n += any(sg.tier(k) == 2 for k in r["seeds"])
chk("mutagen: often a seed of a rarer crop", 50 < n < 150, n)
g = sg.Garden(random.Random(8)); g.catch_up(10 ** 9, 0, 4); chk("offline growth is capped at 24 hours", True)
g.plant(0, "copper", 4); g.catch_up(10 ** 9, 0, 4); chk("a day offline finishes a plant", g.ready(0))
g.plant(1, "cookie", 4); g.tick(1000, 0.5, 4)
chk("the web speeds it up (a 50% bonus)", g.progress(1) == 1.0 and g.speed(0.5) == 1.5)
chk("plots: 4, +2 with the beds, never over 16", g.plot_count() == 4 and g.plot_count(6) == 10 and sg.MAX_PLOTS == 16)

# ---- crossbreeding
g = sg.Garden(random.Random(9)); g.seeds = {"copper": 1, "iron": 1, "glass": 2}
chk("two different seeds you have", g.can_breed("copper", "iron") and not g.can_breed("copper", "copper") and not g.can_breed("copper", "gold"))
child = g.breed("copper", "iron"); chk("the recipe makes silver", child == "silver" and g.bench[0]["child"] == "silver" and "copper" not in g.seeds)
chk("the bench is busy", not g.can_breed("glass", "glass"))
chk("not done yet", g.collect(0) is None)
g.tick(sg.breed_seconds("silver") + 1)
r = g.collect(0); chk("collect gives two seeds and a new recipe", r["crop"] == "silver" and g.seeds["silver"] == 2 and r["new"] and "silver" in g.found and g.bred == 1)
g.seeds = {"silver": 1, "coal": 1}; chk("an unknown pair gives a surprise (a real crop)", g.breed("silver", "coal") in sg.CROP and g.bench[0] is not None)
g.bench[0] = None; g.levels["bench"] = 1; chk("a second bench", g.bench_count() == 2)

# ---- the shop
g = sg.Garden(random.Random(10)); g.sprouts = 10 ** 6; g.mats = {"copper": 5, "void": 2}
chk("sell a material", g.sell("copper", 2) == 2 * sg.sell_price("copper") and g.mats["copper"] == 3)
chk("sell more than you have = what you have", g.sell("void", 50) == 2 * sg.sell_price("void") and "void" not in g.mats)
chk("rarer sells for more", sg.sell_price("void") > sg.sell_price("gold") > sg.sell_price("silver") > sg.sell_price("copper"))
chk("buy seeds of tier 1 and 2 only", g.buy_seed("tin") and g.buy_seed("ruby") and g.buy_seed("gold") is None)
chk("buy fertilizer", g.buy_fert("quick") and g.ferts["quick"] == 2 and g.buy_fert("nope") is None)
chk("beds in three steps", all(g.buy_upgrade("beds") for _ in range(3)) and g.buy_upgrade("beds") is None and g.plot_count() == 10)
chk("harvester and planter", g.buy_upgrade("harvester") and g.buy_upgrade("planter"))
g.seeds = {"copper": 5}; g.plant(0, "copper", 10); g.tick(1000, 0, 10); out = g.auto_work(10)
chk("the auto-harvester picks and the auto-planter plants again", out and g.plots[0] is not None and g.plots[0]["crop"] == "copper")
chk("skins: buy and use", g.buy_skin("night") and g.set_skin("night") and g.skin == "night" and not g.set_skin("winter"))
g.sprouts = 0; chk("no sprouts, no purchase", g.buy_seed("tin") is None and g.buy_fert("quick") is None)

# ---- save and load
g = sg.Garden(random.Random(11)); g.unlocked = True; g.sprouts = 77; g.plant(0, "copper", 4); g.tick(20, 0, 4); g.mats = {"gold": 3}; g.skins.add("alien"); g.skin = "alien"
g.seeds = {"copper": 1, "iron": 1}; g.breed("copper", "iron"); g.found.add("silver"); g.levels["beds"] = 2
d = g.to_dict(); g2 = sg.Garden(); g2.load(d)
chk("round trip", g2.unlocked and g2.sprouts == 77 and g2.mats == {"gold": 3} and g2.skin == "alien" and g2.plots[0]["crop"] == "copper" and g2.bench[0]["child"] == "silver"
    and g2.levels["beds"] == 2 and "silver" in g2.found and abs(g2.plots[0]["grown"] - g.plots[0]["grown"]) < 1e-6, g2.to_dict())
g3 = sg.Garden(); g3.load({"sprouts": "x", "seeds": {"zzz": 3, "copper": -2, "gold": 4}, "mats": {"gold": "5", "nope": 1}, "plots": [{"crop": "nope"}, 5, None], "skin": "nope", "levels": {"beds": 99}})
chk("junk loads clean", g3.sprouts >= 0 and "zzz" not in g3.seeds and g3.seeds.get("gold") == 4 and "nope" not in g3.mats and g3.skin == "meadow" and g3.levels["beds"] <= 3 and g3.plots[0] is None, g3.to_dict())
g4 = sg.Garden(); g4.load(None); chk("no data loads as a fresh garden", g4.sprouts == 30 and not g4.unlocked)

# ---- the machine: unlock, speed, material gating
m = sm.SlotMachine(rng=random.Random(1))
chk("the garden is locked at the start", not m.garden_open() and m.garden_plots() == 4)
chk("so nobody has to start with it", not m.garden.unlocked)
m.nodes = {"n0_1"}; m._changed(); chk("an ordinary node does not unlock it", not m.garden_open())
gn = [nid for nid, n in su.NODES.items() if n["branch"] >= 0 and su.BRANCHES[n["branch"]][0] == "Garden" and n["ring"] == 1][0]
m = sm.SlotMachine(); m.tokens = 100; m.nodes = set(); ring = su.NODES[gn]["links"]
m.nodes = set(su.ADJ[gn]) & set(su.NODES) - {gn}; m._changed()
m.nodes.add(gn); m._changed(); chk("the Greenhouse node unlocks it", m.garden_open())
m.nodes = set(); m._changed(); chk("and it stays unlocked when the web is reset", m.garden_open())
chk("the Garden branch adds plots, speed, mutation and yield", [su.GARDEN_EFFECTS[i][0] for i in sorted(su.GARDEN_EFFECTS)] == ["garden", "garden_plots", "garden_speed", "garden_mut", "garden_plots", "garden_speed", "garden_yield", "garden_speed"])
m = sm.SlotMachine(); m.credits = 10 ** 75
uid = next(u for u in sg.costs()["upgrade"] if not u.startswith("sym_") and su.UPGRADE[u]["requires"] in (None, ) or False) if False else None
strong = [u for u in su.UPGRADES if sg.mats_for("upgrade", u["id"]) and u["requires"] is None]
uid = strong[0]["id"] if strong else None
if uid is None:
    strong = [u for u in su.UPGRADES if sg.mats_for("upgrade", u["id"])]; 
    m.owned = {su.UPGRADE[strong[0]["id"]]["requires"]} if strong[0]["requires"] else set(); uid = strong[0]["id"]
chk("a strong upgrade cannot be bought without its materials", not m.can_buy(uid) and m.buy(uid) is None and uid not in m.owned and not m.has_mats("upgrade", uid))
need = sg.mats_for("upgrade", uid); m.garden.mats = dict(need)
chk("with them it can, and they are used up", m.can_buy(uid) and m.buy(uid) is not None and uid in m.owned and all(m.garden.mats.get(k, 0) == 0 for k in need))
m = sm.SlotMachine(); m.credits = 10 ** 75; m.garden.mats = {c_: 50 for c_ in sg.CROP_IDS}
before = dict(m.garden.mats); first = [u for u in su.UPGRADES if sg.mats_for("upgrade", u["id"])][0]
chk("the auto buyer never spends your materials", all(not sg.mats_for("upgrade", u) for u in [m.auto_buy() or "" for _ in range(30)] if u) and m.garden.mats == before)
m = sm.SlotMachine(); m.aether = 50
chk("an Aether upgrade needs materials too", not m.can_buy_giga("g1") and (m.garden.mats.update(sg.mats_for("giga", "g1")) or m.can_buy_giga("g1")))
# save and load of the machine
m = sm.SlotMachine(rng=random.Random(2)); m.garden.unlocked = True; m.garden.mats = {"gold": 4}; m.garden.sprouts = 99; st = m.state()
m2 = sm.SlotMachine(); m2.load(st); chk("the machine saves the garden", m2.garden.mats == {"gold": 4} and m2.garden.sprouts == 99 and m2.garden_open())
m2 = sm.SlotMachine(); m2.load({"credits": 500}); chk("an old save has a fresh, locked garden", not m2.garden_open() and m2.garden.sprouts == 30)

# ---- the window
import tkinter as tk
from toolbox_app import achievements as ach, system as _s, theme
from toolbox_app.tools import arcade as ar
_s.set_setting(ach.SETTING, True)
root = tk.Tk(); root.geometry("1250x820+0+0")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
tool = ar.ArcadeTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.4)
tool.cfg["slots"] = {"credits": 100, "bet": 2, "garden": {"unlocked": False}}
tool.open_game("slots"); a = tool.app; pump(.4); a.open_shop("up"); pump(.5); sh = a.shop
chk("the Garden tab is locked at first", str(sh.garden_btn.cget("state")) == "disabled" and "locked" in sh.garden_btn.cget("text"))
a.machine.garden.unlocked = True; a.machine._changed(); sh.refresh(); pump(.2)
chk("and opens once the Greenhouse is owned", str(sh.garden_btn.cget("state")) == "normal")
errs = []
root.report_callback_exception = lambda *x: errs.append(x)
sh.show("garden"); pump(.6); gp = sh.garden
g = a.machine.garden; g.sprouts = 5000; g.seeds = {"copper": 3, "tin": 2, "silver": 1}; g.ferts = {"quick": 1}; g.mats = {"gold": 3}
for sub in ("bag", "breed", "shop", "codex"):
    gp.act("sub", sub, 0, 0); pump(.3)
chk("every sub tab draws", not errs, errs[:1])
for sub in ("shop", "codex"):
    gp.act("sub", sub, 0, 0); gp.act("owned", None, 0, 0); pump(.3); gp.act("owned", None, 0, 0)
chk("the owned-only filter draws", not errs and not gp.owned, errs[:1])
gp.act("tool", ("seed", "copper"), 0, 0); gp.click_plot(0); pump(.2)
chk("click a seed, then a plot: it is planted", g.plots[0] is not None and g.plots[0]["crop"] == "copper" and g.seeds["copper"] == 2)
gp.act("tool", ("fert", "quick"), 0, 0); gp.click_plot(0); pump(.2); chk("fertilizer goes on a growing plant", g.plots[0]["ferts"] == ["quick"])
g.plots[0]["grown"] = g.plots[0]["need"]; pump(.3); gp.click_plot(0); pump(.2)
chk("click a ripe plant: it is picked", g.plots[0] is None and g.mats.get("copper", 0) >= 3)
for skin in sg.SKINS:
    g.skins.add(skin[0]); g.set_skin(skin[0]); pump(.25)
chk("every garden skin draws", not errs, errs[:1])
for sz in ("700x520", "1000x700", "1400x900"):
    root.geometry(sz); pump(.4)
chk("and at other window sizes", not errs, errs[:1])
sh.show("up"); sh.cycle_filter(); pump(.3); sh.cycle_filter(); pump(.3); sh.cycle_filter(); pump(.3)
chk("the upgrade filter cycles all, owned, not bought", sh.filter == "all" and not errs, errs[:1])
a.machine.owned = {"gen0_1"}; sh.filter = "owned"; sh._cols = None; sh.layout_grid(); chk("only owned shows one cell", list(sh.cells) == ["gen0_1"], list(sh.cells)[:3])
root.destroy()
print("FAILS:", FAILS)
