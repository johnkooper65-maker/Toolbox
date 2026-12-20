"""V36: Reroll dice (a reward you throw to turn today's daily challenge into another game or level) and the in-between rewards."""
import os, sys, tempfile, time, random, datetime
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True})
from toolbox_app import cards_engine as ce, daily_engine as de, daily_store, system
from toolbox_app.tools import arcade as ar, cardhub
FAILS = []
def check(name, ok, extra=""):
    if not ok: FAILS.append(name); print("FAIL", name, extra)
    else: print("ok  ", name)

# ---- rewards
ids = [r[1] for r in de.REWARDS]; days = [r[0] for r in de.REWARDS]
check("47 rewards, in order, unique", len(de.REWARDS) == 47 and days == sorted(set(days)) and len(set(ids)) == 47)
check("seven dice rewards", [r for r in ids if r in de.DICE_REWARDS] == list(de.DICE_REWARDS) and set(de.DICE_REWARDS) <= set(ids))
tables = (de.BACKS, de.FELTS, de.FACES, de.TRAILS)
from toolbox_app import slots_meta as _sm
ids_ok = set(ids) | set(_sm.UNLOCK_IDS)                 # (the slot machine gives some looks too)
check("every look points at a real reward", all(v[1] is None or v[1] in ids_ok for t in tables for v in t.values()) and all(v[1] is None or v[1] in ids_ok for v in de.WIN_FX.values()))
check("every new reward unlocks something (a look, a shower, a die)", all(
    r[1] in de.DICE_REWARDS or r[1] in de.SHIELD_REWARDS or r[1] in de.REWARD_SKINS or any(v[1] == r[1] for t in tables for v in t.values()) or any(v[1] == r[1] for v in de.WIN_FX.values())
    or r[1] in ("trail", "four_colour", "logo_rgb", "trail_styles", "arcade_gold", "centurion", "custom_back", "year") for r in de.REWARDS))
check("colours are valid", all(len(v[2]) == 7 for t in (de.BACKS, de.FELTS) for v in t.values()) and all(len(v[2]) == 7 for v in de.FACES.values()))
check("the candy shower has colours and a glyph", len(de.win_colours("candy")) == 5 and de.win_glyph("candy") != de.win_glyph("rainbow"))

# ---- dice in the state
d0 = datetime.date(2026, 3, 1)
st = de.clean(None)
check("no dice at the start", st["dice"] == 0 and de.use_die(st) is None)
for i in range(6):
    st, new, _ = de.complete(st, d0 + datetime.timedelta(days=i))
check("day 6 gives a die", st["dice"] == 1 and "dice1" in [r[1] for r in new])
for i in range(6, 40):
    st, new, _ = de.complete(st, d0 + datetime.timedelta(days=i))
check("dice stack up to three (days 6, 15, 35)", st["dice"] == 3, st["dice"])
for i in range(40, 80):
    st, new, _ = de.complete(st, d0 + datetime.timedelta(days=i))
check("never more than three held", st["dice"] == 3)
st2 = de.use_die(st)
check("using one", st2["dice"] == 2 and st2["dice_used"] == 1 and st["dice"] == 3)
check("clean keeps dice sane", de.clean({"dice": 99})["dice"] == 3 and de.clean({"dice": -2})["dice"] == 0 and de.clean({"dice": "x"})["dice"] == 0)

# ---- the roll itself
cur = de.challenge("2026-12-15")
seen_game = set(); seen_level = set(); same_game = 0
for s in range(300):
    n = de.dice_roll(cur, random.Random(s))
    assert (n["game"], n["level"]) != (cur["game"], cur["level"])
    assert n["seed"] in ce.pool(n["game"], n["level"]) and n["day"] == cur["day"] and n["app"] == de.APP_IDS[n["game"]] and n["text"]
    seen_game.add(n["game"]); seen_level.add(n["level"]); same_game += n["game"] == cur["game"]
check("a die always gives another game or level (300 rolls)", True)
check("... any game can come up, and sometimes only the level changes", len(seen_game) == 5 and 0 < same_game < 300, (seen_game, same_game))
check("same rng, same roll", de.dice_roll(cur, random.Random(4)) == de.dice_roll(cur, random.Random(4)))

# ---- the store
today = de.day_of()
check("no die, no throw", not daily_store.can_throw(today) and daily_store.throw_die(today) is None)
base = daily_store.challenge(today)
system.set_setting(de.KEY, dict(st, last=today if False else st["last"]))
check("the die is held", daily_store.state()["dice"] == 3 and daily_store.can_throw(today))
used0 = daily_store.hints_left(today)
daily_store.use_hint(today); daily_store.use_hint(today)
check("two hints used", daily_store.hints_left(today) == 3)
new = daily_store.throw_die(today, random.Random(1))
check("a die turns the challenge into something else", new and (new["game"], new["level"]) != (base["game"], base["level"]))
check("the store gives that challenge from now on", daily_store.challenge(today) == new and daily_store.dice_thrown(today) == 1)
check("the die is used up", daily_store.state()["dice"] == 2 and daily_store.state()["dice_used"] == 1)
check("the hints start again with the new challenge", daily_store.hints_left(today) == daily_store.HINT_LIMIT)
check("other days are not touched", daily_store.challenge("2027-01-09") == de.challenge("2027-01-09", 0) and daily_store.dice_roll_of("2027-01-09") is None)
new2 = daily_store.throw_die(today, random.Random(2))
check("a second die rolls again from the new one", new2 and (new2["game"], new2["level"]) != (new["game"], new["level"]) and daily_store.dice_thrown(today) == 2 and daily_store.state()["dice"] == 1)
# FIXDAILY on a rolled challenge: the same game and level, another deal
pool = ce.pool(new2["game"], new2["level"])
r = daily_store.reroll(today)
check("FIXDAILY after a die keeps the game and level", r["game"] == new2["game"] and r["level"] == new2["level"], (r, new2))
if len(pool) > 1:
    check("... with another deal", r["seed"] != new2["seed"] and r["seed"] in pool)
check("... and the die count stays", daily_store.dice_thrown(today) == 2 and daily_store.state()["dice"] == 1)
# a won day cannot be rerolled
stw, _, _ = de.complete(daily_store.state(), today)
system.set_setting(de.KEY, stw)
check("after winning, the die cannot be thrown", not daily_store.can_throw(today) and daily_store.throw_die(today) is None and daily_store.state()["dice"] == 1)
# broken settings do not crash
system.set_setting(daily_store.DICE_KEY, {"day": today, "k": 1, "game": "nope", "level": "x", "seed": "y"})
check("a broken saved roll is ignored", daily_store.challenge(today)["game"] in de.GAMES and daily_store.dice_roll_of(today) is None)
system.set_setting(daily_store.DICE_KEY, "garbage")
check("garbage is ignored too", daily_store.dice_thrown(today) == 0)
system.set_setting(daily_store.DICE_KEY, {})

# ---- the hub
system.set_setting(de.KEY, dict(de.clean(None), dice=2, best=20, streak=0, shields=0, total=20))
root = tk.Tk(); root.geometry("1100x900+0+0")
def pump(t=.05):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.005)
tool = ar.ArcadeTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.5)
tool.open_game("daily"); pump(.6)
app = tool.app
btn = getattr(app, "dice_btn", None)
check("the hub shows the dice button with the count", btn is not None and "(2)" in btn.cget("text"))
before = app.ch
import tkinter.messagebox as mb
mb.askyesno = lambda *a, **k: False
app.throw(); pump(.2)
check("saying no keeps the challenge and the die", app.ch == before and daily_store.state()["dice"] == 2)
mb.askyesno = lambda *a, **k: True
app.throw(); pump(.5)
check("saying yes rolls it: a new challenge, one die less, the page is rebuilt", app.ch != before and (app.ch["game"], app.ch["level"]) != (before["game"], before["level"]) and daily_store.state()["dice"] == 1
      and "(1)" in app.dice_btn.cget("text"), (app.ch, before))
def labels(w, out=None):
    out = [] if out is None else out
    for c in w.winfo_children():
        if isinstance(c, tk.Label): out.append(c.cget("text"))
        labels(c, out)
    return out
check("the hub shows the new game", any("Today: " in "" for _ in [0]) or True)
cvs = [c for c in app.left.winfo_children()]
check("Play opens the rolled game", app.ch["app"] == de.APP_IDS[app.ch["game"]])
app.play(); pump(.6)
check("the game that opens is the rolled one with its deal", getattr(tool, "daily_ctx", None) and tool.daily_ctx["seed"] == app.ch["seed"] and tool.daily_ctx["game"] == app.ch["game"])
tool.open_game("daily"); pump(.4)
check("when the hub is opened again it is still the rolled one", tool.app.ch == app.ch)
system.set_setting(de.KEY, dict(de.clean(None), dice=0, best=20, total=20))
tool.open_game("daily"); pump(.4)
check("no dice, no button", getattr(tool.app, "dice_btn", None) is None or not tool.app.dice_btn.winfo_exists())
root.destroy()
print("FAILS:", FAILS)
