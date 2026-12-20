"""V36.1: the incremental slot machine's engine: 171 upgrades (60 to 999 sextillion), the prestige web, tokens, ascending, offline income, icons."""
import os, sys, random, math
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
FAILS = []
def chk(n, c, d=""):
    if not c: FAILS.append(n); print("FAIL", n, d)
from toolbox_app import silly_more as sm, slots_upgrades as su, slots_icons as si, slots_garden as sg

# ---- the data
chk("at least 100 upgrades", len(su.UPGRADES) >= 100, len(su.UPGRADES))
chk("ids are unique", len(su.UPGRADE) == len(su.UPGRADES))
chk("cheapest is 60, dearest is 999 sextillion", su.UPGRADES[0]["cost"] == 60 and su.UPGRADES[-1]["cost"] == 999 * 10 ** 69 and su.UPGRADES[-1]["id"] == "omega")
chk("nothing costs more than the last", all(u["cost"] <= su.PRICE_TOP for u in su.UPGRADES))
chk("sorted by price", all(a["cost"] <= b["cost"] for a, b in zip(su.UPGRADES, su.UPGRADES[1:])))
chk("a chain's tier n needs tier n-1", all((u["requires"] is None) == (u["tier"] == 1) for u in su.UPGRADES))
chk("requires point at a cheaper or equal upgrade", all(su.UPGRADE[u["requires"]]["cost"] <= u["cost"] for u in su.UPGRADES if u["requires"]))
chk("every upgrade has an icon that exists", all(u["icon"] in si.DRAW for u in su.UPGRADES), {u["icon"] for u in su.UPGRADES if u["icon"] not in si.DRAW})
chk("every upgrade has a text", all(u["desc"] and u["name"] for u in su.UPGRADES))
chk("roman numerals", [su.roman(n) for n in (1, 4, 9, 12)] == ["I", "IV", "IX", "XII"])
chk("words for big numbers", su.fmt(999e21) == "999 sextillion" and su.fmt(2.5e6) == "2.5 million" and su.fmt(1500) == "1,500")
chk("short numbers", [su.short_number(x) for x in (99999999, 10 ** 9, 999 * 10 ** 21, 10 ** 27)] == ["99999999", "1.00B", "999.0Sx", "1.00Oc"], [su.short_number(x) for x in (99999999, 10 ** 9, 999 * 10 ** 21, 10 ** 27)])
b = su.bonus({"payout_1", "payout_2", "gen0_1", "market_1"})
chk("bonus adds up", abs(b["win_pct"] - 0.03) < 1e-9 and b["income_flat"] > 0 and b["income_pct"] == 0.25, b)
m = sm.SlotMachine()
chk("a chain is locked until the one before is bought", m.locked_by("gen0_2") == "gen0_1" and m.locked_by("gen0_1") is None)
m.credits = 10 ** 6
chk("cannot buy a locked one", m.buy("gen0_2") is None and m.credits == 10 ** 6)
chk("buy the first", m.buy("gen0_1") == 60 and m.credits == 10 ** 6 - 60 and "gen0_1" in m.owned)
chk("cannot buy it twice", m.buy("gen0_1") is None)
chk("then the second", m.buy("gen0_2") is not None)
chk("unknown id", m.buy("nope") is None and m.cost_of("nope") is None)
m = sm.SlotMachine(); m.credits = 10 ** 75
m.garden.mats = {c: 10 ** 6 for c in sg.CROP_IDS}                    # (a few strong upgrades also cost materials of the garden)
n = 0
while True:
    got = m.buy_cheapest = m.auto_buy()
    if not got: break
    n += 1
for u in su.UPGRADES:                                                  # (the auto buyer leaves those with materials to you)
    if u["id"] not in m.owned and m.buy(u["id"]) is not None: n += 1
chk("everything can be bought (auto buyer + the ones with materials) and then maxed", n == len(su.UPGRADES) and m.maxed(), (n, len(m.owned)))
chk("omega doubles wins and income", m.omega() == 2)

# ---- effects
m = sm.SlotMachine(); m.credits = 10 ** 6
for u in ("gen0_1", "refill_1"): m.buy(u)
chk("generator income", abs(m.flat_income() - su.UPGRADE["gen0_1"]["effect"][1]) < 1e-9 and m.income() == m.flat_income())
chk("the Friendly banker gives longer loans and lower interest", m.loan_ease() > 0 and m.loan_interest() < sm.SlotMachine().loan_interest() and m.loan_spins(1000) > sm.SlotMachine().loan_spins(1000))
m = sm.SlotMachine(); m.credits = 10 ** 6; m.buy("gen0_1"); c = m.credits; m._idle = m.idle(10)
chk("idle adds credits", m.credits == c + m._idle and m._idle >= 4)
m = sm.SlotMachine(); m.credits = 10 ** 9; m.buy("market_1"); m.buy("gen0_1")
chk("marketing multiplies income", abs(m.income_mult() - 1.25) < 1e-9 and abs(m.flat_income() - su.UPGRADE["gen0_1"]["effect"][1] * 1.25) < 1e-6)
m = sm.SlotMachine(); m.credits = 10 ** 9
for u in ("interest_1", "interest_2"): m.buy(u)
chk("interest from the credits", abs(m.interest_rate() - 0.0002) < 1e-12 and abs(m.income() - 0.0002 * m.credits) < 1e-3)
m = sm.SlotMachine(); m.credits = 10 ** 9; m.garden.mats = {c: 99 for c in sg.CROP_IDS}
for u in ("stakes_1", "stakes_2", "stakes_3", "stakes_4", "stakes_5"): m.buy(u)
chk("higher stakes: 100%", abs(m.share() - 1.0) < 1e-9 and m.max_bet() * m.lines <= m.credits and (m.max_bet() + 1) * m.lines > m.credits)
m = sm.SlotMachine(); m.credits = 10 ** 9; m.buy("cherry_1"); m.buy("cherry_2")
chk("cherry bonus", m.two_cherries() == sm.TWO_CHERRIES + 2)
m = sm.SlotMachine(credits=10 ** 9, rng=random.Random(5)); m.lines = 1; m.buy("lever_1"); m.buy("gen0_1")
r = m.spin()
chk("spin bonus is seconds of income", r["bonus"] >= 0, r["bonus"])
m = sm.SlotMachine(credits=10 ** 9, rng=random.Random(5)); m.lines = 1; m.set_bet(10)
for u in ("cashback_1", "cashback_2"): m.buy(u)
loss = None
for _ in range(300):
    r = m.spin()
    if not r["win"]: loss = r; break
chk("cashback of a lost bet", loss is not None and loss["cash"] == int(10 * 0.04), loss and loss["cash"])
m = sm.SlotMachine(credits=10 ** 12, rng=random.Random(9)); m.lines = 1
m.owned = {"payout_%d" % i for i in range(1, 11)} | {"lucky_%d" % i for i in range(1, 6)}; m._changed()
wins = lucky = 0
for _ in range(600):
    m.set_bet(10)
    r = m.spin()
    if r["win"]:
        wins += 1; lucky += r["lucky"]
        base = sum(w[2] for w in r["wins"]); exp = int(round(base * 1.15)) * (2 if r["lucky"] else 1)
        chk("win = base x payout (x2 when lucky)", r["win"] == exp, (r["win"], exp))
chk("lucky sometimes", 0 < lucky < wins, (lucky, wins))

# ---- RTP stays sane (gambling must not be the way to a billion)
m = sm.SlotMachine(); allup = set(su.UPGRADE_IDS) - {"omega"}
m.owned = allup; m.nodes = set(su.NODE_IDS) - {su.CENTER}; m._changed()
chk("RTP with everything bought stays below 1.9", m.return_to_player() * m.pay_mult() < 1.9, m.return_to_player() * m.pay_mult())

# ---- tokens and ascending
chk("no tokens for small runs", su.tokens_for(10 ** 11) == 0 and su.tokens_for(10 ** 12) == 0 and su.tokens_for(8 * 10 ** 12) == 2)
chk("tokens grow with the cube root", su.tokens_for(10 ** 18) == 99 or su.tokens_for(10 ** 18) == 100, su.tokens_for(10 ** 18))
chk("token_pct gives more", su.tokens_for(10 ** 18, 1.0) >= 2 * su.tokens_for(10 ** 18) - 1)
m = sm.SlotMachine(); chk("cannot ascend without tokens", m.token_gain() == 0 and m.ascend() == 0 and m.ascensions == 0)
m.credits = 5 * 10 ** 15; m.note_worth()
g = m.token_gain(); chk("tokens for a rich run", g == su.tokens_for(5 * 10 ** 15) and g >= 10, g)
m.owned = {"gen0_1"}; m.spent_on_upgrades = 60; m._changed()
got = m.ascend()
chk("ascend: tokens, reset", got == g and m.tokens == g and m.claimed == g and m.ascensions == 1 and m.owned == set() and m.credits == 100 and m.spent_on_upgrades == 0)
chk("a second ascend straight away gives nothing", m.token_gain() == 0 and m.ascend() == 0)
chk("tokens give income (2% each)", m.income_mult() == 1 + 0.02 * g)
chk("the worth of the old run is banked", m.banked >= 5 * 10 ** 15 and m.run_best == 100)
m.credits = 10 ** 15; m.note_worth()
chk("the next run only adds its own worth (1e15 on top of 5e15 gives 1)", m.token_gain() == su.tokens_for(m.banked + 10 ** 15) - m.claimed and m.token_gain() <= 2, m.token_gain())
m.credits = 10 ** 17; m.note_worth(); chk("and then it gives the difference", m.token_gain() > 0)

# ---- the web
chk("106 nodes (the core, 13 branches of 8 and the Threshold)", len(su.NODES) == 106 and su.RINGS == 8)
chk("every node has a link back to the core", all(n["links"] for nid, n in su.NODES.items() if nid != su.CENTER))
def reachable_all():
    seen = {su.CENTER}; todo = [su.CENTER]
    while todo:
        x = todo.pop()
        for y in su.ADJ[x]:
            if y not in seen: seen.add(y); todo.append(y)
    return seen
chk("the web is one piece", reachable_all() == set(su.NODES))
chk("web nodes have icons for their branches", all(k in si.DRAW for k in si.BRANCH_ICONS) and "core" in si.DRAW)
chk("a web of rings tied with strands", sum(1 for n in su.NODES.values() for l in n["links"] if su.NODES[l]["ring"] == n["ring"] and n["ring"]) >= 32)
m = sm.SlotMachine(); m.tokens = 1000
chk("cannot buy a node that is not next to the core or an owned node", not m.can_buy_node("n0_2") and m.buy_node("n0_2") is None)
chk("a first ring node can be bought", m.can_buy_node("n0_1") and m.buy_node("n0_1") == 1 and m.tokens == 999)
chk("then its neighbour", m.can_buy_node("n0_2") and m.buy_node("n0_2") == 2)
chk("not twice", m.buy_node("n0_1") is None and m.node_cost("n0_1") is None)
chk("the core is not for sale", m.buy_node(su.CENTER) is None)
chk("the strand: ring 2 of the next spoke touches ring 2 of this one", "n1_2" in su.ADJ["n0_2"])
m.tokens = 0; chk("no tokens, no node", m.buy_node("n1_1") is None)
m = sm.SlotMachine(); m.tokens = 10 ** 6; m.garden.mats = {c: 99 for c in sg.CROP_IDS}      # (the outer rings of every branch also cost garden materials)
for nid in su.NODE_IDS:
    pass
for _ in range(5):
    for nid in su.NODE_IDS:
        if nid != su.CENTER and m.can_buy_node(nid): m.buy_node(nid)
chk("the whole web can be bought from the core outwards", len(m.nodes) == len(su.NODES) - 1, len(m.nodes))
pb = m.pbonus()
chk("web totals", pb["income_pct"] > 4 and pb["start_credits"] >= 10 ** 18 and pb["autobuy"] and pb["lever"] == 1.0 and pb["offline"] == 0.5 and pb["offline_hours"] == 24 and pb["machine_nodes"] == 8, pb)
chk("the machine tier shows the Machine branch", m.machine_tier() == 8, m.machine_tier())
chk("every ascension starts with the Head start credits", sm.SlotMachine().credits_after_ascend() == 100 and m.credits_after_ascend() >= 10 ** 18)
m = sm.SlotMachine(); m.nodes = {"n0_1"}; m._changed()
chk("income from the web", abs(m.income_mult() - 1.10) < 1e-9)
chk("tier 0 at the start", sm.SlotMachine().machine_tier() == 0)

# ---- saving, loading, offline
m = sm.SlotMachine(); m.credits = 12345; m.owned = {"gen0_1", "gen0_2"}; m.nodes = {"n0_1", "n7_1"}; m.tokens = 4; m.claimed = 9; m.banked = 77; m.ascensions = 2; m.spent_on_upgrades = 360; m._changed()
st = m.state(); m2 = sm.SlotMachine(); m2.load(st)
chk("state round trip", m2.owned == m.owned and m2.nodes == m.nodes and m2.tokens == 4 and m2.claimed == 9 and m2.banked == 77 and m2.ascensions == 2 and m2.credits == 12345, m2.state())
m2 = sm.SlotMachine(); m2.load({"credits": "x", "owned": ["gen0_1", "zzz", 5, "gen9_9"], "nodes": ["n0_1", "core", "q"], "tokens": -4, "bet": 0, "claimed": 1e99})
chk("bad saves load clean", m2.owned == {"gen0_1"} and m2.nodes == {"n0_1"} and m2.tokens == 0 and m2.credits == 100 and m2.bet >= 1, m2.state())
m2 = sm.SlotMachine(); m2.load({"credits": 10 ** 80}); chk("credits are capped", m2.credits == sm.MAX_CREDITS)
old = sm.SlotMachine(); old.load({"credits": 500, "up": {"payout": 3}, "refills": 1})
chk("an old save (levels) loads: credits stay, no upgrades", old.credits == 500 and old.owned == set())
m = sm.SlotMachine(); m.credits = 10 ** 6; m.buy("gen0_1")
m.nodes = {"n7_1", "n7_2", "n7_3", "n7_4"}; m._changed()
st = m.state(); st["at"] = 1000.0
m3 = sm.SlotMachine(); m3.load(st, now=1000.0 + 3600)
want = int(m3.flat_income() * 3600 * 0.10)
chk("offline income with the Night shift", m3.offline_gain == want and want > 0 and m3.credits == st["credits"] + want, (m3.offline_gain, want))
m3 = sm.SlotMachine(); m3.load(st, now=1000.0 + 3600 * 100)
chk("offline income stops after 8 hours", m3.offline_gain == int(m3.flat_income() * 3600 * 8 * 0.10))
m.nodes = set(); m._changed(); st = m.state(); st["at"] = 1000.0
m3 = sm.SlotMachine(); m3.load(st, now=10 ** 6); chk("no Night shift, no offline income", m3.offline_gain == 0)

# ---- icons
for k in si.KEYS:
    im = si.icon(k, 3)
    if im.size != (54, 54) or im.getbbox() is None: chk("icon " + k, False, im.size)
chk("gray and locked keep the shape", si.gray(si.icon("gem")).getbbox() == si.icon("gem").getbbox() and si.locked(si.icon("gem")).getbbox() == si.icon("gem").getbbox())
g = si.gray(si.icon("gem")); px = [p for p in g.getdata() if p[3]]
chk("gray is dark and gray", max(max(p[:3]) for p in px) < 90 and all(abs(p[0] - p[1]) < 6 for p in px))
print("FAILS:", FAILS)
