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

print("FAILS:", FAILS)
