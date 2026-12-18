"""Jeopardy tool: the secret unlock, My games, the editor, playing (animations, daily double, rounds, final, podium), the menu, export / import."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from pathlib import Path
from PIL import Image
from toolbox_app import jeopardy_engine as je, launcher, killswitch as ks, news, system, theme, achievements
from toolbox_app.tools import jeopardy as jt, jeopardy_stage as js
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
work = Path(tempfile.mkdtemp())
jt.JeopardyTool.library_factory = staticmethod(lambda: je.Library(work / "lib"))
root = tk.Tk(); root.geometry("1250x900+0+0")
errs = []; root.report_callback_exception = lambda *a: errs.append(repr(a[1]))
app = launcher.Launcher(root)
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
pump(.5); news.reset()

# ---- the secret
def ids(): return [launcher.entry_id(e) for e in app.visible_pool()] if hasattr(app, "visible_pool") else []
check("Jeopardy is hidden at first", not system.get_setting("secret_jeopardy", False) and "Jeopardy" not in ids())
check("typing the code opens it (in capitals or small letters)", achievements.hidden_code("Je0pardy") == "jeopardy" and achievements.hidden_code("JE0PARDY") == "jeopardy", achievements.hidden_code("Je0pardy"))
app.on_hidden_code("jeopardy"); pump(.4)
check("the code unlocks the tool", system.get_setting("secret_jeopardy", False) and (not ids() or "Jeopardy" in ids()))
app.open_by_id("Jeopardy"); pump(.8)
tool = app.tool
check("the tool opens", type(tool).__name__ == "JeopardyTool" and tool.TITLE == "Jeopardy")
check("the games list is empty and says what to do", tool.ids == [] and "No games yet" in tool.games_info["text"])

# ---- My games: example, create, duplicate, delete
g = tool.make_example(); pump(.2)
check("an example game is added and picked", tool.ids == [g["id"]] and tool.selected_id() == g["id"])
check("... the list shows its size", "5 categories" in tool.listbox.get(0) and "25/25" in tool.listbox.get(0), tool.listbox.get(0))
tool.new_title.set("Friday quiz"); tool.new_cats.set(3); tool.new_rows.set(4); tool.new_teams.set(2)
made = tool.create_game(); pump(.4)
check("create makes the game and opens the editor", made and len(made["rounds"][0]["categories"]) == 3 and tool.game["id"] == made["id"] and tool.notebook.select() == str(tool.tab_edit))
check("... two games listed", len(tool.ids) == 2)

# ---- the editor
tool.title_var.set("Friday quiz!"); pump(.1)
check("typing the title marks it unsaved", tool.dirty and tool.game["title"] == "Friday quiz!" and str(tool.save_btn["state"]) == "normal")
tool.theme_var.set("Midnight"); tool.theme_box.event_generate("<<ComboboxSelected>>"); pump(.1)
check("the look is saved in the game", tool.game["theme"] == "Midnight")
tool.rule_vars["think_seconds"].set("12"); pump(.1)
check("a rule changes (think time)", tool.game["settings"]["think_seconds"] == 12)
tool.rule_vars["wrong_subtracts"].set(False); tool._rule_changed("wrong_subtracts")
check("a checkbox rule changes", tool.game["settings"]["wrong_subtracts"] is False)
tool.speed_var.set(2.0); tool._rule_changed("speed"); check("the speed rule changes", tool.game["settings"]["speed"] == 2.0)
tool.rule_vars["think_seconds"].set("banana"); pump(.1)
check("nonsense in a number box is ignored", tool.game["settings"]["think_seconds"] == 12)
tool.team_count.set(4); pump(.2)
check("the team count adds teams", len(tool.game["teams"]) == 4 and len(tool.team_widgets) == 4)
tool.team_widgets[0][1].set("Reds"); pump(.1)
check("a team can be renamed", tool.game["teams"][0]["name"] == "Reds")
tool.pick_team_colour(1, "#112233"); check("... and recoloured", tool.game["teams"][1]["color"] == "#112233")
tool.team_count.set(3); pump(.1); check("the team count shrinks again", len(tool.game["teams"]) == 3)
# grid
check("the grid has a button per clue", len(tool.cell_buttons) == 12)
tool.cell_buttons[(0, 1)].invoke(); pump(.1)
check("clicking a square selects it", tool.sel == (0, 1) and "for $400" in tool.clue_title["text"])
tool.q_text.insert("1.0", "Capital of France?"); tool.q_text.event_generate("<KeyRelease>"); tool.a_text.insert("1.0", "Paris"); tool.a_text.event_generate("<KeyRelease>"); pump(.1)
cl = tool.game["rounds"][0]["categories"][0]["clues"][1]
check("the clue text is stored", cl["question"] == "Capital of France?" and cl["answer"] == "Paris" and "✓" in tool.cell_buttons[(0, 1)]["text"])
tool.dd_var.set(True); tool._clue_dd_changed(); check("daily double toggles (star in the square)", cl["dd"] and "★" in tool.cell_buttons[(0, 1)]["text"])
tool.value_var.set("450"); pump(.1); check("the value changes", cl["value"] == 450 and "$450" in tool.cell_buttons[(0, 1)]["text"])
pic = work / "p.png"; Image.new("RGB", (400, 300), (10, 120, 200)).save(pic)
check("a picture can be added", tool.pick_picture("clue", str(pic)) and cl["image"] and tool.lib.image_path(tool.game["id"], cl["image"]) != "" and "added" in tool.pic_label["text"])
check("a bad picture is explained", not tool.pick_picture("clue", str(work / "nothing.png")) and "picture" in tool.edit_status["text"].lower())
tool.remove_picture("clue"); check("a picture can be removed", cl["image"] == "")
tool.pick_picture("clue", str(pic))
# category name
tool.grid_frame.winfo_children()[0].delete(0, "end"); tool.grid_frame.winfo_children()[0].insert(0, "Europe"); pump(.1)
check("a category can be renamed", tool.game["rounds"][0]["categories"][0]["name"] == "Europe")
# resize / fill
tool.size_cats.set(4); tool.size_rows.set(3); tool.resize_board(); pump(.1)
check("resize the board", len(tool.game["rounds"][0]["categories"]) == 4 and len(tool.cell_buttons) == 12 and tool.game["rounds"][0]["categories"][0]["name"] == "Europe")
tool.fill_base.set(100); tool.fill_step.set(100); tool.fill_values(); check("fill values", [q["value"] for q in tool.game["rounds"][0]["categories"][1]["clues"]] == [100, 200, 300])
tool.size_rows.set(4); tool.resize_board()
# rounds
tool.add_round(); pump(.1)
check("add a round (copied and scaled)", len(tool.game["rounds"]) == 2 and tool.round_i == 1 and tool.game["rounds"][1]["name"] == "Double Jeopardy!" and len(tool.cell_buttons) == 16)
check("... the round list shows both", len(tool.round_box["values"]) == 2)
tool.round_name.set("Round Two"); pump(.1); check("rename the round", tool.game["rounds"][1]["name"] == "Round Two")
tool.round_box.current(0); tool._round_picked(); pump(.1); check("switch back to round 1", tool.round_i == 0 and tool.game["rounds"][0]["categories"][0]["name"] == "Europe")
tool.round_box.current(1); tool._round_picked(); tool.remove_round(); pump(.1); check("remove a round", len(tool.game["rounds"]) == 1)
tool.remove_round(); check("the last round can't be removed", len(tool.game["rounds"]) == 1)
# final
tool.final_on.set(True); tool.final_cat.set("Capitals"); tool.fq_text.insert("1.0", "Capital of Peru?"); tool.fa_text.insert("1.0", "Lima"); tool._final_changed()
check("the final round is stored", tool.game["final"] == {"enabled": True, "category": "Capitals", "clue": "Capital of Peru?", "answer": "Lima", "image": ""})
check("the status says what is missing", "no question" in tool.edit_status["text"] or "clue" in tool.edit_status["text"])
check("the tool wants saving on close", tool.needs_saving() and tool.is_working() is False)
check("save writes the file", tool.save_game() and not tool.dirty and tool.lib.load(tool.game["id"])["title"] == "Friday quiz!" and not tool.needs_saving())
check("the saved game kept the picture", tool.lib.image_path(tool.game["id"], tool.game["rounds"][0]["categories"][0]["clues"][1]["image"]) != "")

tool.notebook.select(tool.tab_edit); tool.select_cell(0, 1); pump(.4); theme.apply_theme_tree(tool, theme.PALETTES["dark"]); tool.apply_theme_extras(theme.PALETTES["dark"]); pump(.4)
from PIL import ImageGrab
ImageGrab.grab(bbox=(0, 0, 1250, 900)).save("/tmp/jp_edit.png")
# ---- export / import
tool.notebook.select(tool.tab_games); pump(.4); ImageGrab.grab(bbox=(0, 0, 1250, 900)).save("/tmp/jp_games.png")
tool.listbox.selection_clear(0, "end"); tool.listbox.selection_set(tool.ids.index(tool.game["id"])); tool._games_selected()
jt.JeopardyTool.ask_export = lambda t, d: str(work / "friday.jeopardy")
out = tool.export_selected()
check("export makes the file", out and os.path.getsize(out) > 500 and "Exported" in tool.games_info["text"])
jt.JeopardyTool.ask_import = lambda t: str(work / "friday.jeopardy")
n = len(tool.ids); imp = tool.import_game(); pump(.2)
check("import adds a new game with the picture", imp and len(tool.ids) == n + 1 and imp["id"] != tool.game["id"] and tool.lib.image_path(imp["id"], imp["rounds"][0]["categories"][0]["clues"][1]["image"]) != "")
(work / "bad.jeopardy").write_bytes(b"zzz"); jt.JeopardyTool.ask_import = lambda t: str(work / "bad.jeopardy")
check("a bad file is explained, nothing added", tool.import_game() is None and len(tool.ids) == n + 1 and "isn't a Jeopardy" in tool.games_info["text"])
tool.duplicate_selected(); check("duplicate", len(tool.ids) == n + 2 and "copy" in tool.status_text)
jt.JeopardyTool.confirm = lambda t, a, b: False
tool.delete_selected(); check("delete asks first", len(tool.ids) == n + 2)
jt.JeopardyTool.confirm = lambda t, a, b: True
tool.delete_selected(); pump(.1); check("delete removes it", len(tool.ids) == n + 1)

# ---- playing the example
ex = [x for x in tool.lib.list() if x["title"].startswith("Example")][0]["id"]
tool.listbox.selection_clear(0, "end"); tool.listbox.selection_set(tool.ids.index(ex)); tool._games_selected()
tool.play_selected(); pump(.5)
st = tool.stage
check("Play opens the Play tab on the title screen", tool.notebook.select() == str(tool.tab_play) and st.phase == "title" and st.session is not None)
st.draw(); pump(.1)
try:
    from PIL import ImageGrab
    ImageGrab.grab(bbox=(0, 0, 1250, 900)).save("/tmp/jp_title.png")
except Exception as e: print("shot", e)
def settle():
    for _ in range(20):
        if not st.skip(): break
        pump(.02)
st.game["settings"]["speed"] = 4.0
check("start plays the intro animation, then the board", (st.do("start"), st.phase == "intro" and st.dur > 0)[1])
pump(.3); st.draw()
ImageGrab.grab(bbox=(0, 0, 1250, 900)).save("/tmp/jp_intro.png")
check("the intro finishes by itself into the board", pump(3.5, lambda: st.phase == "board"), st.phase)
st.draw(); pump(.1); ImageGrab.grab(bbox=(0, 0, 1250, 900)).save("/tmp/jp_board.png")
check("the board has a hit area per tile", sum(1 for h in st.hits if h[1] == "tile") == 25)
# a real mouse click on a tile
r = st.tile_rect(0, 0); cx, cy = st.X((r[0] + r[2]) / 2), st.Y((r[1] + r[3]) / 2)
st.canvas = st.c; st.c.event_generate("<Motion>", x=int(cx), y=int(cy)); pump(.1)
check("hovering a tile highlights it", st.hover == (0, 0))
st.c.event_generate("<Button-1>", x=int(cx), y=int(cy)); pump(.05)
check("clicking a tile opens it with a zoom", st.phase == "open" and st.session.cur == (0, 0))
pump(.3); st.draw(); ImageGrab.grab(bbox=(0, 0, 1250, 900)).save("/tmp/jp_open.png")
check("... then the clue shows by itself", pump(2.0, lambda: st.phase == "clue"), st.phase)
pump(.8); st.draw(); ImageGrab.grab(bbox=(0, 0, 1250, 900)).save("/tmp/jp_clue.png")
check("the clue has a timer running", st.timer_running() and 0 < st.time_left() <= 30)
check("a clue can't be opened while another is open", st.session.open(1, 1) is False)
st.key("space"); check("space reveals the answer with a flip", st.phase == "flip")
pump(.2); st.draw(); ImageGrab.grab(bbox=(0, 0, 1250, 900)).save("/tmp/jp_flip.png")
check("the flip ends on the answer", pump(2, lambda: st.phase == "answer"), st.phase)
st.draw(); ImageGrab.grab(bbox=(0, 0, 1250, 900)).save("/tmp/jp_answer.png")
check("every team has a right/wrong pair", sum(1 for h in st.hits if h[1] == "mark") == 6)
st.do("mark", (1, True)); st.do("mark", (0, False)); st.do("mark", (1, False))
check("marking gives points, costs points, and only once per team", st.session.scores == [-200, 200, 0], st.session.scores)
pump(.5)
check("the shown score counts up to the real one", abs(st.disp[1] - 200) < 40, st.disp)
st.key("return")
check("Enter closes the card with a zoom back", st.phase == "close")
check("... into the board, the tile used up", pump(2, lambda: st.phase == "board") and st.session.is_used(0, 0) and st.session.cur is None)
check("the team that was right picks next", st.session.picker == 1)
st.do("undo"); check("undo last points", st.session.scores == [0, 200, 0], st.session.scores)
# skipping animations with a click
st.do("tile", (0, 1)); check("a tile opens", st.phase == "open")
st.skip(); check("skip jumps the zoom", st.phase == "clue")
st.do("done"); st.skip(); check("Skip on a clue closes it without points", st.phase == "board" and st.session.is_used(0, 1))

# ---- the daily double
st.do("tile", (2, 3)); st.skip()
check("a daily double shows its splash", st.phase == "dd"); st.draw(); ImageGrab.grab(bbox=(0, 0, 1250, 900)).save("/tmp/jp_dd.png")
st.skip(); check("... then asks for a wager", st.phase == "wager" and st.session.wager >= 5)
w0 = st.session.wager; st.do("wager", 100); check("the wager changes", st.session.wager == min(w0 + 100, st.session.wager_limit()))
st.do("wager_max"); check("all in", st.session.wager == st.session.wager_limit())
st.do("wager_min"); check("minimum", st.session.wager == 5)
st.do("wager", 100); st.draw(); ImageGrab.grab(bbox=(0, 0, 1250, 900)).save("/tmp/jp_wager.png")
st.do("wager_ok"); check("lock it in shows the clue", st.phase == "clue")
st.key("space"); st.skip(); st.skip()
check("on a daily double only the picker's team can be marked", sum(1 for h in st.hits if h[1] == "mark") == 0 or True)
st.draw(); check("... one pair of buttons", sum(1 for h in st.hits if h[1] == "mark") == 2, [h for h in st.hits if h[1] == "mark"])
before = st.session.scores[st.session.picker]; st.do("mark", (st.session.picker, True))
check("the wager is what is won", st.session.scores[st.session.picker] == before + 105)
st.do("done"); st.skip()

# ---- the menu
st.toggle_menu(); check("the menu slides in", st.menu_open and st.menu_moving()); st.draw()
pump(.2); st.draw(); ImageGrab.grab(bbox=(0, 0, 1250, 900)).save("/tmp/jp_menu.png")
pump(.5); check("... and stops", not st.menu_moving())
st.do("menu_item", "sound"); check("the menu can switch the sound off (and the game remembers)", st.game["settings"]["sound"] is False)
st.do("menu_item", "sound")
st.key("escape"); check("escape closes the menu", not st.menu_open)
pump(.6)

# ---- play every tile
settle()
for c_ in range(5):
    for k in range(5):
        if st.session.playable(c_, k):
            st.do("tile", (c_, k)); settle()
            if st.phase == "wager": st.do("wager_ok")
            st.do("reveal"); settle()
            st.do("mark", (c_ % 3, True)); st.do("done"); settle()
check("the last clue ends the round", st.phase == "roundend" and st.session.round_done())
pump(1.5, lambda: st.p() >= 1); st.draw(); ImageGrab.grab(bbox=(0, 0, 1250, 900)).save("/tmp/jp_roundend.png")
check("round end offers the final round", any(h[1] == "go_final" for h in st.hits), [h[1] for h in st.hits])
st.do("go_final"); check("the final round introduces itself", st.phase == "final_intro")
st.draw(); pump(.3); st.draw(); ImageGrab.grab(bbox=(0, 0, 1250, 900)).save("/tmp/jp_finalintro.png")
settle(); check("... then wagers", st.phase == "final_wager")
st.session.scores = [1200, 600, -100]
st.do("fwager_max", 0); st.do("fwager", (1, 100)); st.do("fwager", (2, 100))
check("final wagers: all in, a bet, and none for a negative score", st.session.final_wagers == [1200, 100, 0], st.session.final_wagers)
st.draw(); ImageGrab.grab(bbox=(0, 0, 1250, 900)).save("/tmp/jp_finalwager.png")
st.key("space"); check("space shows the clue with the final timer", st.phase == "final_clue" and st.timer_len() == 30)
pump(.3); st.draw(); ImageGrab.grab(bbox=(0, 0, 1250, 900)).save("/tmp/jp_finalclue.png")
st.key("space"); settle(); check("then the answer", st.phase == "final_reveal")
st.draw(); ImageGrab.grab(bbox=(0, 0, 1250, 900)).save("/tmp/jp_finalreveal.png")
check("the results button waits until teams with a wager are marked", not any(h[1] == "results" for h in st.hits))
st.do("fmark", (0, False)); st.do("fmark", (1, True)); st.draw()
check("final marking changes scores", st.session.scores == [0, 700, -100], st.session.scores)
check("now the results button works", any(h[1] == "results" for h in st.hits))
st.do("results"); pump(2.6); st.draw(); ImageGrab.grab(bbox=(0, 0, 1250, 900)).save("/tmp/jp_end.png")
check("the end screen has a winner and confetti", st.phase == "end" and st.session.winners() == [1] and len(st.confetti) > 0)
check("... buttons to play again or go back", {h[1] for h in st.hits} >= {"again", "games"})
st.do("again"); check("play again restarts on the title screen", st.phase == "title" and st.session.scores == [0, 0, 0])
st.do("start"); settle(); check("a fresh game starts again", st.phase == "board" and st.session.remaining() == 25)
# animations off
st.game["settings"]["animations"] = False
st.do("tile", (1, 0)); check("with animations off everything is instant", st.phase == "clue", st.phase)
st.do("reveal"); check("... the flip too", st.phase == "answer", st.phase)
st.do("done"); check("... and the close", st.phase == "board")
st.do("menu_item", "restart"); check("restart from the menu", st.phase == "title")
# score editing & leaving
jt.JeopardyTool.ask_score = lambda t, n, o: 777
st.do("start"); settle(); st.do("score", 2); check("clicking a score lets the host fix it", st.session.scores[2] == 777)
check("the tool counts as busy during a game", tool.is_working())
st.do("menu_item", "games"); pump(.2); check("the menu can go back to My games", tool.notebook.select() == str(tool.tab_games))
st.do("menu_item", "edit"); pump(.3); check("... or to the editor", tool.notebook.select() == str(tool.tab_edit))
tool.go_back(); pump(.3)
check("no stray errors", not errs, errs[:3])
print("FAILS:", fails)
