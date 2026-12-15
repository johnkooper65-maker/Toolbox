"""Daily challenge engine: deterministic, winnable, streaks and rewards."""
import os, sys, datetime
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import daily_engine as de, cards_engine as ce
FAILS = []
def check(n, ok, extra=""):
    if not ok: FAILS.append(n); print("FAIL", n, extra)
    else: print("ok  ", n)

d0 = datetime.date(2026, 12, 11)
seen = set(); good = True
for i in range(400):
    day = d0 + datetime.timedelta(days=i)
    c = de.challenge(day)
    c2 = de.challenge(de.day_of(day))
    if c != c2: good = False
    if c["seed"] not in ce.pool(c["game"], c["level"]): good = False; print("bad seed", c)
    if c["level"] not in ce.LEVELS[c["game"]]: good = False
    seen.add((c["game"], c["level"]))
check("400 days: deterministic, seed from a solved pool, valid level", good)
check("every game comes round (all 5 games)", {g for g, _ in seen} == set(de.GAMES))
check("levels vary", len(seen) >= 10, str(len(seen)))
# five days in a row show five different games
days = [de.challenge(d0 + datetime.timedelta(days=i))["game"] for i in range(5)]
check("five days = five games", len(set(days)) == 5)

st = de.clean(None)
check("empty state", st["streak"] == 0 and st["best"] == 0 and de.streak(st, "2026-12-11") == 0)
st, new, already = de.complete(st, "2026-12-11")
check("first win: streak 1, reward 1 unlocked", st["streak"] == 1 and [r[1] for r in new] == ["back_crimson"] and not already)
st2, new2, already2 = de.complete(st, "2026-12-11")
check("same day twice changes nothing", already2 and new2 == [] and st2["streak"] == 1 and st2["total"] == 1)
st, new, _ = de.complete(st, "2026-12-12")
check("second day: streak 2, ace skin", st["streak"] == 2 and [r[1] for r in new] == ["skin_ace"])
st, new, _ = de.complete(st, "2026-12-13")
check("third day: trail", [r[1] for r in new] == ["trail"] and de.has(st, "trail"))
check("streak counts on the next day without a win yet", de.streak(st, "2026-12-14") == 3)
check("streak is gone after a missed day", de.streak(st, "2026-12-15") == 0)
st, new, _ = de.complete(st, "2026-12-16")
check("miss a day: streak restarts at 1, best stays 3", st["streak"] == 1 and st["best"] == 3 and new == [])
check("rewards stay unlocked after a broken streak", de.has(st, "trail") and de.has(st, "skin_ace"))
nxt, left = de.next_reward(st, "2026-12-16")
check("next reward + days left from the running streak", nxt[1] == "four_colour" and left == 3, str((nxt, left)))
# a long run
st = de.clean(None)
for i in range(100):
    st, new, _ = de.complete(st, d0 + datetime.timedelta(days=i))
n100 = len([r for r in de.REWARDS if r[0] <= 100])
check("100 days: every reward up to day 100 unlocked (V36 has in-between ones, and more come up to day 365)", n100 == 29 and
      len(de.unlocked_ids(st)) == n100 and de.next_reward(st, d0 + datetime.timedelta(days=99))[0][0] == 110)
for i in range(100, 365):
    st, new, _ = de.complete(st, d0 + datetime.timedelta(days=i))
check("365 days: all rewards unlocked", len(de.unlocked_ids(st)) == len(de.REWARDS) and de.next_reward(st, d0 + datetime.timedelta(days=364))[0] is None)
check("done list is capped", len(st["done"]) <= de.KEEP_DAYS and st["total"] == 365)
check("the milestones are in order and unique", [r[0] for r in de.REWARDS] == sorted({r[0] for r in de.REWARDS}) and len({r[1] for r in de.REWARDS}) == len(de.REWARDS) and len(de.REWARDS) >= 19)
check("every look has a reward that exists", all(v[1] is None or v[1] in {r[1] for r in de.REWARDS} for t in (de.BACKS, de.FELTS, de.FACES, de.TRAILS) for v in t.values()) and all(v[1] is None or v[1] in {r[1] for r in de.REWARDS} for v in de.WIN_FX.values()))
check("ranks", de.rank(de.clean(None)) == "Newcomer" and de.rank(st) == "Year legend" and de.rank({"best": 100}) == "Centurion" and de.rank({"best": 8}) == "Card sharp")
check("new looks are available at the end", {"prism", "royal", "neon"} <= set(de.available(de.BACKS, st)) and "rose" in de.available(de.FACES, st) and "snow" in de.available(de.TRAILS, st))
check("skins from rewards", set(de.skins(st)) == {"ace", "joker", "crown"})
check("backs/felts/trails available once unlocked", "gold" in de.available(de.BACKS, st) and "black" in de.available(de.FELTS, st) and "hearts" in de.available(de.TRAILS, st))
fresh = de.clean(None)
check("locked ones are not available", de.available(de.BACKS, fresh) == ["classic"] and de.available(de.FELTS, fresh) == ["green"] and de.available(de.TRAILS, fresh) == [])
check("pick falls back to the free one", de.pick(de.BACKS, "gold", fresh, "classic") == "classic")
check("calendar", len(de.calendar(st, "2026-12-11", 14)) == 14 and de.calendar(st, "2026-12-11", 14)[-1][0] == "2026-12-11")
bad = de.clean({"done": ["x", 5, "2026-01-02"], "streak": -3, "best": "z", "last": "nonsense"})
check("clean survives junk", bad["done"] == ["2026-01-02"] and bad["streak"] == 0 and bad["last"] == "2026-01-02")
# streak shields
st = de.clean(None)
for i in range(9):
    st, new, _ = de.complete(st, d0 + datetime.timedelta(days=i))
check("9 days: the shield reward gives a shield", st["shields"] == 1 and "shield" in [r[1] for r in new])
gap = d0 + datetime.timedelta(days=10)                    # day 9 was missed
check("a shield covers one missed day", de.streak(st, gap) == 9 and de.shield_saves(st, gap))
st2, new2, _ = de.complete(st, gap)
check("winning after the gap: the streak goes on and the shield is used", st2["streak"] == 10 and st2["shields"] == 0 and st2["used"] == 1)
check("two missed days are covered too", de.streak(st, d0 + datetime.timedelta(days=11)) == 9 and de.shield_saves(st, d0 + datetime.timedelta(days=11)))
st3, _n, _a = de.complete(st, d0 + datetime.timedelta(days=11))
check("... one shield is used and the streak goes on", st3["streak"] == 10 and st3["shields"] == 0 and st3["used"] == 1)
# a two week holiday costs ONE shield, however many days it is
two = dict(st); two["shields"] = 2
back = d0 + datetime.timedelta(days=8 + 15)               # last win on day 8, back after a fortnight
check("14 missed days: the streak is still alive with a shield", de.streak(two, back) == 9 and de.shield_saves(two, back))
st4, _n, _a = de.complete(two, back)
check("... only ONE shield is used (not one per day)", st4["shields"] == 1 and st4["used"] == st["used"] + 1 and st4["streak"] == 10, st4)
# saved-up shields: two holidays
later = back + datetime.timedelta(days=40)
check("the second shield covers a second holiday", de.streak(st4, later) == 10)
st5, _n, _a = de.complete(st4, later)
check("... and then none are left", st5["shields"] == 0 and st5["streak"] == 11)
very = later + datetime.timedelta(days=30)
check("with no shield left a break ends the streak", de.streak(st5, very) == 0)
st6, _n, _a = de.complete(st5, very)
check("... and the next win starts again at 1", st6["streak"] == 1)
check("no shield is used when nothing was missed", de.complete(st, d0 + datetime.timedelta(days=9))[0]["shields"] == 1)
check("shield_saves is false today and yesterday", not de.shield_saves(st, d0 + datetime.timedelta(days=8)) and not de.shield_saves(st, d0 + datetime.timedelta(days=9)))
check("a new player has no shield cover", not de.shield_saves(de.clean(None), d0))
st = de.clean({"shields": 9})
check("never more than 2 shields", st["shields"] == 2)
print("FAILS:", FAILS)
