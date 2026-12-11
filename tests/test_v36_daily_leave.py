"""36: a daily challenge board is not saved: leaving or restarting it after some moves asks first."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True})
from toolbox_app import cards_engine as ce, daily_engine as de
from toolbox_app.tools import arcade as ar
_orig = ce.pool
ce.pool = lambda g, l: _orig(g, l) or tuple(range(1, 40))
FAILS = []
def check(n, ok, extra=""):
    print(("ok   " if ok else "FAIL ") + n + (" " + str(extra) if not ok and extra else ""))
    if not ok: FAILS.append(n)
root = tk.Tk(); root.geometry("1000x860+0+0")
def pump(t=.05):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.005)
tool = ar.ArcadeTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.5)
asked = []; answer = {"yes": False}
ar.ArcadeTool.confirm_unsaved = staticmethod(lambda title, text, parent: (asked.append((title, text)), answer["yes"])[1])
today = de.day_of(__import__("datetime").date.today()); ch = de.challenge(today)
def play(ch):
    tool.open_game(ch["app"], daily=ch); pump(.5); return tool.app
def make_move(a):
    """Do one real move of the board (whatever game it is) so there is progress to lose."""
    g = a.game
    if hasattr(a, "log"):
        a.log.append(("m", ("t", 0, 0), ("t", 1)))       # a logged move is what counts as progress
    else:
        g.moves = max(1, getattr(g, "moves", 0))
for game in ("freecell", "klondike", "spider", "pyramid", "tripeaks"):
    ch = dict(de.challenge(today)); 
    cand = [de.challenge(de.day_of(__import__("datetime").date.today() + __import__("datetime").timedelta(days=i))) for i in range(0, 20)]
    ch = next((c for c in cand if c["game"] == game), None)
    if ch is None: print("skip", game); continue
    asked.clear(); a = play(ch)
    check(game + ": a fresh board asks nothing on the back button", a.daily and not a.daily_has_progress())
    tool.back_btn.invoke(); pump(.3)
    check(game + ": ...and leaves at once", asked == [] and tool.app.ID == "daily", (asked, getattr(tool.app, "ID", None)))
    a = play(ch); make_move(a)
    check(game + ": after a move there is progress to lose", a.daily_has_progress())
    answer["yes"] = False; asked.clear(); tool.back_btn.invoke(); pump(.3)
    check(game + ": the back button warns, and No keeps the board", len(asked) == 1 and "not saved" in asked[0][1] and tool.app is a and a.daily_has_progress(), asked)
    answer["yes"] = True; tool.back_btn.invoke(); pump(.4)
    check(game + ": Yes leaves", tool.app.ID == "daily")
    a = play(ch); make_move(a); asked.clear(); answer["yes"] = False
    a.new_game(); pump(.2)
    check(game + ": Restart warns too, and No keeps the board", len(asked) == 1 and asked[0][0].startswith("Restart") and a.daily_has_progress(), asked)
    answer["yes"] = True; asked.clear(); a.new_game(); pump(.5)
    check(game + ": Yes restarts", len(asked) == 1 and not a.daily_has_progress(), asked)
    make_move(a); answer["yes"] = False; asked.clear(); tool.go_back = tool.go_back
    # the tool's own Back to menu button (BaseTool.go_back)
    left = []; tool.on_back = lambda: left.append(1); tool.go_back(); pump(.2)
    check(game + ": Back to menu warns and stays on the board", len(asked) == 1 and left == [] and tool.app is a)
    tool.open_game("daily"); pump(.3)
# a won board does not ask
ch = next(c for c in cand if c["game"] == "freecell"); a = play(ch); make_move(a)
a.daily_result = {"streak": 1}; asked.clear(); tool.back_btn.invoke(); pump(.3)
check("a finished board does not ask", asked == [])
# normal (saved) games never ask
tool.open_game("freecell"); pump(.4); a = tool.app; make_move(a); asked.clear()
check("a normal game is saved, so there is no warning", not a.daily_has_progress())
tool.back_btn.invoke(); pump(.3)
check("and the back button just goes", asked == [])
print("FAILS:", FAILS); root.destroy(); sys.exit(1 if FAILS else 0)
