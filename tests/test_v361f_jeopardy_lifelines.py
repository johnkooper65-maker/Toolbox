"""Jeopardy (secret tool): customizable lifelines, up to 4. Engine rules, the stage (buttons, team chooser, effects), the host window, the editor."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import random, json
from pathlib import Path
import tkinter as tk
from toolbox_app import jeopardy_engine as je
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)

# ---------------- engine
check("six effects", set(je.LIFELINE_EFFECTS) == {"hint", "time", "double", "safe", "pass", "reroll"} and je.MAX_LIFELINES == 4)
g = je.new_game(teams=3); check("a new game has no lifelines", g["lifelines"] == [])
check("old games (no key) load with none", je.clean({"rounds": [{"categories": [{"clues": [{}]}]}]})["lifelines"] == [])
ll = je.new_lifeline("time", uses=9, amount=9999)
check("numbers are limited", ll["uses"] == 5 and ll["amount"] == 300 and ll["name"] == "More time", ll)
check("double is in half steps between 1.5 and 5", je.new_lifeline("double", amount=2.74)["amount"] == 2.5 and je.new_lifeline("double", amount=0.1)["amount"] == 1.5 and je.new_lifeline("double", amount=99)["amount"] == 5.0)
check("bad things are dropped", je.clean_lifeline({"effect": "fire"}) is None and je.clean_lifeline("x") is None)
check("name and colour are cleaned", je.clean_lifeline({"effect": "safe", "name": "x" * 99, "color": "nope"})["name"] == "x" * 24 and je.clean_lifeline({"effect": "safe", "color": "nope"})["color"] == "#a855f7" and je.clean_lifeline({"effect": "safe", "name": "  ", "color": "#ABCDEF"})["color"] == "#abcdef")
g["lifelines"] = [je.new_lifeline(e) for e in je.LIFELINE_ORDER]
check("at most 4 are kept", len(je.clean(g)["lifelines"]) == 4)
g["lifelines"] = [{"effect": "zzz"}, je.new_lifeline("hint"), 5, je.new_lifeline("pass")]
check("junk between them is skipped", [l["effect"] for l in je.clean(g)["lifelines"]] == ["hint", "pass"])
check("a clue's hint is kept and limited", je.clean({"rounds": [{"categories": [{"clues": [{"hint": "h" * 999}]}]}]})["rounds"][0]["categories"][0]["clues"][0]["hint"] == "h" * 200)
check("auto hint", je.auto_hint("Mars") == "Starts with M  -  4 letters" and je.auto_hint("The Amazon").endswith("in 2 words") and je.auto_hint("  ") == "" and je.auto_hint("(x)") == "")
check("the example game has lifelines and a written hint", len(je.example_game()["lifelines"]) == 4 and je.example_game()["rounds"][0]["categories"][0]["clues"][1]["hint"])
check("lifeline_detail", "+15 seconds" in je.lifeline_detail(je.new_lifeline("time")) and "x2" in je.lifeline_detail(je.new_lifeline("double")))
# export / import keep them
lib = je.Library(Path(tempfile.mkdtemp()) / "lib")
ex = je.example_game(); lib.save(ex); out = str(Path(tempfile.mkdtemp()) / "x.jeopardy"); lib.export(ex, out); back = lib.import_file(out)
check("a shared file keeps the lifelines", [l["effect"] for l in back["lifelines"]] == ["hint", "time", "double", "safe"])

def game(effects, teams=3, **kw):
    g = je.new_game(teams=teams, cats=2, rows=3)
    for c in g["rounds"][0]["categories"]:
        for q in c["clues"]: q["question"] = "A clue"; q["answer"] = "Mars"
    g["settings"].update(daily_doubles=0, think_seconds=30); g["settings"].update(kw)
    g["lifelines"] = [e if isinstance(e, dict) else je.new_lifeline(e) for e in effects]
    return je.clean(g)
s = je.Session(game(["hint", "time", "double", "safe", ]), rng=random.Random(1))
check("nothing can be used when no clue is open", s.why_not(0, 0) and s.use_lifeline(0, 0)["ok"] is False)
s.open(0, 0)
check("everyone can use everything on a normal clue", s.teams_for(0) == [0, 1, 2] and s.teams_for(3) == [0, 1, 2])
r = s.use_lifeline(1, 0)
check("hint: text from the answer, one use gone, once per clue", r["ok"] and r["text"] == "Hint: Starts with M  -  4 letters" and s.left[1][0] == 0 and s.teams_for(0) == [0, 2])
s.game["rounds"][0]["categories"][0]["clues"][0]["hint"] = "Red and dusty"
check("the written hint wins", s.hint_text() == "Red and dusty" and s.use_lifeline(0, 0)["text"] == "Hint: Red and dusty")
check("time adds seconds", s.use_lifeline(0, 1)["ok"] and s.extra_time() == 15 and s.use_lifeline(2, 1)["ok"] and s.extra_time() == 30)
check("double: x2 for that team only", s.use_lifeline(1, 2)["ok"] and s.stake_for(1) == 400 and s.stake_for(0) == 200 and s.stake() == 200)
check("double: right gives double, wrong takes double", s.mark(1, True) == 400 and s.scores[1] == 400)
s.open if False else None
s.close(); s.open(0, 1)
check("fx are fresh on the next clue", s.extra_time() == 0 and s.fx["boost"] == {} and s.fx["log"] == [])
check("double again: uses left are per team", s.left[1][2] == 0 and not s.can_use(1, 2) and s.can_use(0, 2) and "No use" in s.why_not(1, 2))
check("safe: a wrong answer costs nothing", s.use_lifeline(0, 3)["ok"] and s.mark(0, False) == 0 and s.scores[0] == 0 and s.mark(2, False) == -s.clue(0, 1)["value"])
check("a team that answered cannot use one", "answered" in s.why_not(0, 2) and "answered" in s.why_not(2, 3))
check("undo still works with it", s.undo_last() and s.scores[2] == 0)
s.close(); s.open(0, 2)
# pass
p = je.Session(game(["pass", "reroll"]), rng=random.Random(2)); p.open(0, 0)
check("pass: no penalty, team out of this clue", p.use_lifeline(0, 0)["ok"] and p.mark(0, False) == 0 and p.mark(0, True) == 0 and p.scores[0] == 0 and 0 in p.fx["passed"] and "passed" in p.why_not(0, 1))
check("pass is not for a lone team", not je.Session(game(["pass"], teams=1)).__class__ or (lambda q: (q.open(0, 0), q.why_not(0, 0))[1])(je.Session(game(["pass"], teams=1))) == "There is nobody to pass to.")
check("the others can still answer", p.mark(1, True) == 200 and p.scores[1] == 200)
# reroll
q = je.Session(game(["reroll"]), rng=random.Random(3)); q.open(1, 1)
r = q.use_lifeline(2, 0)
check("reroll asks the stage to release the clue", r["ok"] and q.fx["reroll"] is True)
check("release puts it back unused, with nothing left of the effects", q.release() and q.cur is None and not q.is_used(1, 1) and q.playable(1, 1) and q.fx["log"] == [] and q.left[2][0] == 0)
check("and it can be opened again", q.open(1, 1))
# daily double
d = je.Session(game(["hint", "double", "reroll", "pass"], daily_doubles=0), rng=random.Random(4))
d.dd_cells[0] = {(0, 1)}; d.picker = 2; d.open(0, 1)
check("daily double: only the picker, no double, no new clue", d.teams_for(0) == [2] and d.teams_for(1) == [] and d.teams_for(2) == [] and "bet" in d.why_not(2, 1) and "swapped" in d.why_not(2, 2) and d.teams_for(3) == [2])
d.set_wager(50)
check("daily double: a hint is fine", d.use_lifeline(2, 0)["ok"])
# no hint, no answer
n = je.Session(game(["hint"]), rng=random.Random(5)); n.game["rounds"][0]["categories"][0]["clues"][0]["answer"] = ""; n.open(0, 0)
check("no hint to give: not used up", "no hint" in n.why_not(0, 0) and n.left[0][0] == 1)
# wrong does not subtract setting
w = je.Session(game(["double"], wrong_subtracts=False), rng=random.Random(6)); w.open(0, 0); w.use_lifeline(0, 0)
check("when wrong answers cost nothing, double doubles only the win", w.mark(1, False) == 0 and w.mark(0, True) == 400)
# no lifelines at all: the old rules are untouched
o = je.Session(game([]), rng=random.Random(7)); o.open(0, 0)
check("no lifelines: nothing to use", o.lifelines == [] and o.teams_for(0) == [] and o.mark(0, False) == -200 and o.extra_time() == 0)

# ---------------- the window
from toolbox_app import theme
from toolbox_app.tools import jeopardy as jt, jeopardy_stage as js
work = Path(tempfile.mkdtemp())
jt.JeopardyTool.library_factory = staticmethod(lambda: je.Library(work / "lib"))
root = tk.Tk(); root.geometry("1250x900+0+0")
errs = []; root.report_callback_exception = lambda *a: errs.append(repr(a[1]))
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
tool = jt.JeopardyTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.5)
gm = tool.make_example(); pump(.2)
check("the example game appears with its lifelines", gm and len(gm["lifelines"]) == 4)
tool.listbox.selection_clear(0, "end"); tool.listbox.selection_set(0); tool._games_selected()
# -- the editor
tool.edit_selected(); pump(.4)
check("the editor lists the lifelines (4 of 4), add is off", len(tool.ll_widgets) == 4 and str(tool.ll_add_btn.cget("state")) == "disabled" and "4 of 4" in tool.ll_info.cget("text"))
tool.remove_lifeline(3); pump(.2)
check("remove one: 3 rows, add is on, the game is changed and unsaved", len(tool.game["lifelines"]) == 3 and len(tool.ll_widgets) == 3 and str(tool.ll_add_btn.cget("state")) == "normal" and tool.dirty)
tool.add_lifeline(); pump(.2)
check("add: a new row, with an effect not used yet when it can", len(tool.game["lifelines"]) == 4 and tool.game["lifelines"][3]["effect"] in je.LIFELINE_EFFECTS)
check("add at 4 does nothing", tool.add_lifeline() is False and len(tool.game["lifelines"]) == 4)
row = tool.ll_widgets[1]
row["amt"].set("40"); pump(.1)
check("typing the seconds changes the game", tool.game["lifelines"][1]["amount"] == 40, tool.game["lifelines"][1])
row["name"].set("Extra seconds"); row["uses"].set("2"); pump(.1)
check("name and uses change", tool.game["lifelines"][1]["name"] == "Extra seconds" and tool.game["lifelines"][1]["uses"] == 2)
row["eff"].set("Safety net"); tool._lifeline_changed(1, effect_changed=True); pump(.1)
check("a new effect: its colour, and the amount box is off", tool.game["lifelines"][1]["effect"] == "safe" and tool.game["lifelines"][1]["color"] == "#a855f7" and not row["amt_box"].winfo_manager())
check("a custom name stays when the effect changes", tool.game["lifelines"][1]["name"] == "Extra seconds")
row["eff"].set("Double or nothing"); tool._lifeline_changed(1, effect_changed=True); pump(.1)
check("double shows its factor", tool.game["lifelines"][1]["amount"] == 2.0 and row["amt_label"].cget("text") == "Times" and row["amt"].get() == "2")
tool.pick_lifeline_colour(1, "#112233"); check("the colour", tool.game["lifelines"][1]["color"] == "#112233")
tool.notebook.select(tool.tab_edit); tool.select_cell(0, 1); pump(.3)
check("the hint field shows the clue's hint", tool.hint_var.get().startswith("Starts with a G") and str(tool.hint_entry.cget("state")) == "normal")
tool.hint_var.set("New hint"); pump(.1)
check("editing the hint changes the clue", tool.game["rounds"][0]["categories"][0]["clues"][1]["hint"] == "New hint")
theme.apply_theme_tree(tool, theme.PALETTES["dark"]); tool.apply_theme_extras(theme.PALETTES["dark"]); pump(.4)
from PIL import ImageGrab
def snap(path):
    pump(.25); ImageGrab.grab(bbox=(0, 0, 1250, 900)).save(path)
tool.update_idletasks(); snap("/tmp/jp_edit_ll.png")
check("save keeps it", tool.save_game() and tool.lib.load(tool.game["id"])["lifelines"][1]["name"] == "Extra seconds" and tool.lib.load(tool.game["id"])["rounds"][0]["categories"][0]["clues"][1]["hint"] == "New hint")
# -- playing (back to the four of the example)
tool.game["lifelines"] = [je.new_lifeline("hint"), je.new_lifeline("time"), je.new_lifeline("double"), je.new_lifeline("safe")]; tool.save_game()
tool.play_current(); pump(.5)
st = tool.stage; st.game["settings"]["speed"] = 4.0
def settle():
    for _ in range(25):
        if not st.skip(): break
        pump(.02)
st.do("start"); settle(); pump(3.5, lambda: st.phase == "board")
check("on the board every team shows a dot per lifeline", st.phase == "board" and len(st.session.lifelines) == 4)
st.draw(); pump(.1); snap("/tmp/jp_ll_board.png")
st.do("tile", (0, 1)); settle(); pump(2.0, lambda: st.phase == "clue"); pump(.9)
check("clue open", st.phase == "clue")
st.draw(); check("one button per lifeline", sorted(h[2] for h in st.hits if h[1] == "lifeline") == [0, 1, 2, 3], [h for h in st.hits if h[1] == "lifeline"])
t0 = st.timer_len()
st.do("lifeline", 0); st.draw()
check("hint: asks which team (3 can use it)", st.ll_pick == 0 and sum(1 for h in st.hits if h[1] == "lifeline_team") == 3)
snap("/tmp/jp_ll_pick.png")
st.do("lifeline_cancel"); check("cancel", st.ll_pick is None)
st.do("lifeline", 0); st.do("lifeline_team", (0, 1)); st.draw()
check("the hint is shown, one use is gone", st.session.fx["log"] and "Hint:" in st.session.fx["log"][0]["text"] and st.session.left[1][0] == 0 and st.ll_note and "Team 2 used Hint" in st.ll_note[0], st.ll_note)
st.do("lifeline", 1); st.do("lifeline_team", (1, 0)); st.draw()
check("more time: the timer is longer", st.timer_len() == t0 + 15 and st.session.extra_time() == 15)
st.do("lifeline", 2); st.do("lifeline_team", (2, 2)); st.draw()
labels_ok = st.session.stake_for(2) == 2 * st.session.stake_for(0)
check("double: team 3 plays for double", labels_ok)
st.key("4"); st.draw()
check("key 4 asks for the safety net (teams 1 and 3 can use it)", st.ll_pick == 3 and len(st.session.teams_for(3)) == 3)
st.do("lifeline_cancel"); st.draw()
snap("/tmp/jp_ll_clue.png")
info = st.host_info()
check("the host window gets the hint and what was used", info["hint"] and "Team 2: Hint" in info["lifelines"] and "Team 1: More time" in info["lifelines"] and "Team 3: Double or nothing" in info["lifelines"], info)
tool.open_host_window(); pump(.5)
check("the host window shows both", "Hint you can give" in tool._host_labels["hint"].cget("text") and "Lifelines used" in tool._host_labels["ll"].cget("text"), (tool._host_labels["hint"].cget("text"), tool._host_labels["ll"].cget("text")))
st.do("mark", (2, False)); check("a wrong double costs double", st.session.scores[2] == -2 * 400 + 0 or st.session.scores[2] == -2 * st.session.clue(0, 1)["value"], st.session.scores)
st.do("reveal"); settle(); pump(1.0, lambda: st.phase == "answer")
st.draw(); check("answer phase: marks are drawn", st.phase == "answer")
st.do("mark", (0, True)); st.do("done"); settle(); pump(1.0, lambda: st.phase == "board")
check("back on the board, the used lifelines are gone from the dots", st.session.left[2][2] == 0 and st.session.left[1][0] == 0)
# pass and reroll on a fresh game
st.game["lifelines"] = [je.new_lifeline("pass"), je.new_lifeline("reroll")]
st.session.game["lifelines"] = st.game["lifelines"]; st.session.left = [[1, 1] for _ in st.session.scores]
st.do("tile", (1, 0)); settle(); pump(2.0, lambda: st.phase == "clue"); pump(.3)
st.do("lifeline", 0); st.do("lifeline_team", (0, 1)); st.draw()
check("pass: the team is greyed out, its button is gone", 1 in st.session.fx["passed"] and not any(h[1] == "mark" and h[2][0] == 1 for h in st.hits))
sc = list(st.session.scores); st.do("mark", (1, False)); check("a passed team cannot be marked", st.session.scores == sc and 1 not in st.marks, (sc, st.session.scores))
snap("/tmp/jp_ll_pass.png")
st.do("lifeline", 1); st.do("lifeline_team", (1, 2)); settle()
check("new clue: the card closes and the clue is NOT used up", pump(2.0, lambda: st.phase == "board") and not st.session.is_used(1, 0) and st.session.cur is None, (st.phase, st.session.cur))
st.do("tile", (1, 0)); settle(); pump(2.0, lambda: st.phase == "clue")
check("it can be played later", st.phase == "clue" and st.session.cur == (1, 0))
check("no Tk errors", not errs, errs)
root.destroy()
print("FAILS:", fails)
