import os, sys, random
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
FAILS = []
def check(n, c, d=""):
    if not c: FAILS.append(n); print("FAIL", n, d)
from toolbox_app import silly_more as sm, daily_engine as de

# ---- slots
m = sm.SlotMachine(credits=1000)
check("max bet: 75% of the credits over 8 patterns", m.max_bet() * m.lines <= 750 and (m.max_bet() + 1) * m.lines > 750, m.max_bet())
m.credits = 10 ** 6
check("max bet grows with the credits", m.max_bet() == 93750 and m.max_bet() * m.lines <= 750000)
check("ladder goes past 100", m.ladder()[-1] > 100 and 250 in m.ladder() and 1000 in m.ladder(), m.ladder())
m.bet = 100; m.bet_step(1); check("step up from 100 is 250", m.bet == 250, m.bet)
m.bet_step(-1); check("step down is back to 100", m.bet == 100)
m.bet = m.max_bet(); m.set_bet(m.bet); check("max bet stays", m.bet == 93750)
m.bet_step(1); check("no step above the max", m.bet == 93750)
check("total of the max bet fits and can spin", m.total_bet() <= 0.75 * m.credits and m.can_spin())
m.credits = 100; m.set_bet(m.bet); check("losing credits lowers the bet", m.total_bet() <= 75 or m.bet == 1, (m.bet, m.total_bet()))
m = sm.SlotMachine(credits=5); m.set_bet(5); check("tiny balance: smallest bet", m.bet == 1 and not m.can_spin())
m = sm.SlotMachine(credits=1000); m.set_bet(10 ** 9); check("any number is lowered to the max", m.bet == m.max_bet())
m = sm.SlotMachine(); m.load({"credits": 20000, "bet": 777}); check("a saved odd bet loads", m.bet == 777 and m.total_bet() <= 15000, m.bet)
m = sm.SlotMachine(); m.load({"credits": 100, "bet": 5000}); check("a saved bet is lowered at load", m.total_bet() <= 75 or m.bet == 1, m.bet)
m = sm.SlotMachine(credits=1000, rng=random.Random(3))
for _ in range(60):
    if not m.can_spin(): break
    m.spin(); m.set_bet(m.bet)
    check("bet stays within 75%% or the minimum (credits %d)" % m.credits, m.total_bet() <= max(0.75 * m.credits, m.lines) or not m.can_spin())
m.lines = 3; m.credits = 1000; m.set_bet(1000); check("fewer patterns allow a bigger bet per pattern", m.bet == 250, m.bet)

# ---- shields
st = de.clean({}); day = "2026-01-01"
import datetime
d0 = datetime.date(2026, 1, 1)
def win(st, i): return de.complete(st, (d0 + datetime.timedelta(days=i)).isoformat())[0]
for i in range(9): st = win(st, i)
check("shield unlocked at day 9, one held", st["shields"] == 1, st)
for i in range(9, 9 + 14): st = win(st, i)
check("shield refills by itself up to the cap", st["shields"] == 2 and st["refill"] == 0, st)
for i in range(23, 23 + 14): st = win(st, i)
check("never above the cap", st["shields"] == de.max_shields(st["best"]), st)
# use one: miss days, come back
st = win(st, 60); check("a shield was used", st["used"] == 1 and st["shields"] == 1, st)
for i in range(61, 61 + 7): st = win(st, i)
check("7 wins give it back", st["shields"] == 2, st)
st2 = de.clean({"streak": 3, "best": 3, "shields": 0}); st2 = de.complete(st2, "2026-03-01")[0]
check("no refill before the first shield is unlocked", st2["shields"] == 0 and st2["refill"] == 0, st2)
st3 = de.clean({"streak": 12, "best": 12, "shields": 0, "last": "2026-03-01", "done": ["2026-03-01"], "refill": 6})
st3 = de.complete(st3, "2026-03-02")[0]
check("the seventh win gives a shield", st3["shields"] == 1 and st3["refill"] == 0, st3)
check("junk refill is cleaned", de.clean({"refill": "x", "best": 20})["refill"] == 0 and de.clean({"best": 20, "refill": 99})["refill"] < de.REFILL_DAYS)

# ---- incremental slot machine: engine
FAILS2 = []
def chk(n, c, d=""):
    if not c: FAILS2.append(n); print("FAIL", n, d)
m = sm.SlotMachine()
chk("starts with 100", m.credits == 100 and sm.START_CREDITS == 100)
m.credits = 3; m.refill(); chk("refill adds 50 (no fresh start)", m.credits == 53, m.credits)
m.credits = 1000
chk("costs go from 80 to 1,000,000,000", min(sm.upgrade_cost(u, 0) for u in sm.UPGRADE_IDS) == 80 and sm.upgrade_cost("golden", 0) == 10 ** 9)
chk("no price above 1B", all(sm.upgrade_cost(u, l) <= 10 ** 9 for u in sm.UPGRADE_IDS for l in range(sm.UPGRADE[u][2])))
chk("price None at max", sm.upgrade_cost("payout", 20) is None)
chk("buy refill: pays and levels", m.buy("refill") == 80 and m.credits == 920 and m.level("refill") == 1 and m.refill_amount() == 75)
chk("cannot afford golden", m.buy("golden") is None and m.level("golden") == 0 and m.credits == 920)
chk("unknown id", m.buy("nope") is None)
m.credits = 10 ** 10
for _ in range(20): m.buy("payout")
chk("payout maxed at 20 levels, +200%", m.level("payout") == 20 and abs(m.pay_mult() - 3.0) < 1e-9 and m.buy("payout") is None)
m = sm.SlotMachine(); m.credits = 10 ** 12
for u in sm.UPGRADE_IDS:
    while m.buy(u) is not None: pass
chk("everything can be bought and is then maxed", m.maxed() and sum(m.up.values()) == sm.TOTAL_LEVELS == 91, (sm.TOTAL_LEVELS, m.up))
chk("golden doubles on top", abs(m.pay_mult() - 6.0) < 1e-9)
m = sm.SlotMachine(); m.credits = 1000; m.buy("income")
chk("income: 1 a second", m.income() == 1 and m.idle(2.5) == 2 and m.idle(0.5) == 1 and m.credits == 1000 - 200 + 3, m.credits)
m = sm.SlotMachine(); m.credits = 1000000; m.up["interest"] = 5
chk("interest from the credits", abs(m.income() - 500) < 1e-6 and m.idle(1) == 500)
chk("no time no credits", m.idle(0) == 0 and sm.SlotMachine().idle(10) == 0)
m = sm.SlotMachine(credits=10 ** 6); m.up["betshare"] = 5
chk("higher stakes: 100% of the credits", m.max_bet() * m.lines <= 10 ** 6 and (m.max_bet() + 1) * m.lines > 10 ** 6, m.max_bet())
m = sm.SlotMachine(); m.up["cherry"] = 3
chk("cherry bonus", m.two_cherries() == 8 and sm.line_win(("cherry", "cherry", "lemon"), 2, m.two_cherries()) == 16)
# cashback and lucky: force a losing / winning picture with a fixed strip
m = sm.SlotMachine(credits=1000, rng=random.Random(5)); m.up["cashback"] = 10; m.lines = 1; m.set_bet(10)
loss = None
for _ in range(200):
    r = m.spin()
    if not r["win"]: loss = r; break
chk("cashback pays 20% of a lost bet", loss is not None and loss["cash"] == 2, loss and loss["cash"])
m = sm.SlotMachine(credits=10 ** 6, rng=random.Random(9)); m.up["lucky"] = 10; m.up["payout"] = 10
wins = lucky = 0
for _ in range(400):
    r = m.spin()
    if r["win"]:
        wins += 1; lucky += r["lucky"]
        base = sum(w[2] for w in r["wins"]); exp = int(round(base * 2.0)) * (2 if r["lucky"] else 1)
        chk("win = base x payout (x2 when lucky)", r["win"] == exp, (r["win"], exp))
chk("lucky happens sometimes", lucky > 0 and lucky < wins, (lucky, wins))
m = sm.SlotMachine(); m.load({"credits": 5000, "up": {"payout": 4, "refill": 99, "golden": "x", "zzz": 1}, "refills": 3, "passive": 12})
chk("upgrades load clean", m.up == {"payout": 4, "refill": 10} and m.refills == 3 and m.passive == 12 and m.state()["up"] == m.up, m.up)
chk("a fresh machine starts with 100 and RTP unchanged", abs(sm.SlotMachine().return_to_player() - 0.9237486644) < 1e-6)
chk("achievements for credits up to 1B", {"slots_bank_1k", "slots_bank_1b", "slots_up_1", "slots_maxed", "slots_golden", "slots_income", "slots_refill3"} <= {a[0] for a in __import__("toolbox_app.arcade_achievements", fromlist=["x"]).ACHIEVEMENTS})
print("FAILS2:", FAILS2)
FAILS += FAILS2
print("FAILS:", FAILS)
