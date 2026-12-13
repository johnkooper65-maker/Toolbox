"""V35.2: the arcade menu moves only while hovered (and is cheap), Tic-tac-toe O is a whole circle, its end screen has one frame chain."""
import os, sys, time, tempfile, tkinter as tk
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
FAILS = []
def check(n, ok, extra=""):
    if not ok: FAILS.append(n); print("FAIL", n, extra)
    else: print("ok  ", n)
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True})
from toolbox_app.tools import arcade as ar
root = tk.Tk(); root.geometry("1000x800+0+0")
errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.005)
tool = ar.ArcadeTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.6); tool.fast = True
c = tool.menu
# ---- the menu
tool.menu_leave(); pump(.2)
check("not hovered: the timer stops", tool.menu_job is None and not tool.menu_hover)
before = c.find_all(); n0 = len(before)
pump(.3)
check("... and nothing is redrawn (the same items stay)", c.find_all() == before)
tool.menu_enter(); pump(.15)
check("hovered: it runs", tool.menu_job is not None and tool.menu_hover)
pump(.2); check("... and redraws (new items)", c.find_all() != before)
check("the item count stays the same (no leaks)", abs(len(c.find_all()) - n0) < 60, (len(c.find_all()), n0))
tool.menu_leave(); pump(.2)
check("leaving stops it again", tool.menu_job is None)
sel = tool.sel
tool.menu_key(type("E", (), {"keysym": "Right"})()); pump(.1)
check("a key still moves the choice while it is not hovered", tool.sel != sel and tool.menu_job is None)
cache = tool.menu_cache
tool.draw_menu(); check("a still picture is not redrawn from scratch", tool.menu_cache == cache)
t0 = time.perf_counter()
for i in range(20): tool.draw_menu()
per = (time.perf_counter() - t0) / 20 * 1000
check("a moving frame is cheap (%.1f ms)" % per, per < 12, per)
# ---- tic-tac-toe
tool.open_game("tictactoe"); pump(.4)
a = tool.app
check("the menu timer is gone inside a game", tool.menu_job is None)
a.board = list(a.board); a.board[4] = "O"; a.mark_t[4] = time.perf_counter() - 5; a.draw(); pump(.1)
kinds = [a.canvas.type(i) for i in a.canvas.find_withtag("m4")]
check("a finished O is a full circle (ovals, no arcs)", kinds and all(k == "oval" for k in kinds), kinds)
a.mark_t[4] = time.perf_counter(); a.mark_key[4] = None; a.draw(); pump(.05)
check("while it draws itself in it is an arc", any(a.canvas.type(i) == "arc" for i in a.canvas.find_withtag("m4")))
pump(.4)
a.new_game(); a.board = ["X", "X", "", "O", "O", "", "", "", ""]; a.turn = "X"
a.play_human(2)
draws = [0]; orig = a.draw
def counted(): draws[0] += 1; orig()
a.draw = counted
pump(1.0)
check("the end screen draws about 30 times a second, not hundreds (%d)" % draws[0], 10 <= draws[0] <= 45, draws[0])
check("no errors", not errs, errs)
print("FAILS:", FAILS)
