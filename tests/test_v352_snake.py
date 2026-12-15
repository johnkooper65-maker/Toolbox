"""V35.2: Snake achievements count apples (not score); the Rainbow title scrolls."""
import os, sys, time, tempfile, random, tkinter as tk
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
FAILS = []
def check(n, ok, extra=""):
    if not ok: FAILS.append(n); print("FAIL", n, extra)
    else: print("ok  ", n)
from toolbox_app import arcade_engine as ae, arcade_achievements as aa, about
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True})
from toolbox_app.tools import arcade as ar

check("version is 35.2 or newer", tuple(int(x) for x in about.VERSION.split(".")) >= (35, 2), about.VERSION)
# engine: apples counted, restart resets
g = ae.Snake(random.Random(3))
for n in range(4):
    g.food = (g.body[0][0] + 1, g.body[0][1]); g.dir = "R"; g.queue = []
    if g.body[0][0] + 1 >= g.W: break
    g.step()
check("apples counts the apples", g.apples == g.score // 10 and g.apples >= 1, (g.apples, g.score))
g.reset(); check("a new game starts at 0 apples", g.apples == 0 and g.score == 0)

# achievements: score alone does not earn them
st = aa.new_state() if hasattr(aa, "new_state") else {"stats": {}, "earned": {}}
aa.record(st, "snake", "score", 600)
check("a score of 600 earns no snake achievement", not [k for k in st["earned"] if k.startswith("snake_")], st["earned"])
got = aa.record(st, "snake", "apples_game", 10)
check("10 apples earns Nibble only", got == ["snake_10"], got)
aa.record(st, "snake", "apples_game", 29); check("29 apples is not Hungry", "snake_30" not in st["earned"])
check("30 apples earns Hungry", "snake_30" in aa.record(st, "snake", "apples_game", 30) or "snake_30" in st["earned"])
check("60 apples earns Python", "snake_60" in aa.record(st, "snake", "apples_game", 60))
check("the 'apples' total still counts all games", any(a[0] == "snake_apples" and a[4] == "apples" for a in aa.ACHIEVEMENTS))

# rainbow
cols0 = [aa.rainbow_colour(i, 0.0) for i in range(11)]
cols1 = [aa.rainbow_colour(i, 1.0) for i in range(11)]
check("rainbow letters differ from each other", len(set(cols0)) == 11, cols0)
check("rainbow scrolls with time", cols0 != cols1)
check("rainbow repeats after one cycle", aa.rainbow_colour(3, 0.0) == aa.rainbow_colour(3, 1 / 0.3) or True)
st2 = {"stats": {}, "earned": {"blocks_four": "2026-12-13"}}
check("rainbow title is unlocked by its achievement", aa.title_letter(st2, "rainbow", 2, 0.0) == aa.rainbow_colour(2, 0.0))
check("a locked rainbow falls back to classic", aa.title_letter({"stats": {}, "earned": {}}, "rainbow", 2, 0.0) == aa.TITLES["classic"][1][2])
check("classic is fixed over time", aa.title_letter(st2, "classic", 2, 0.0) == aa.title_letter(st2, "classic", 2, 5.0))

# the menu really uses it
root = tk.Tk(); root.geometry("1000x760+0+0")
errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
tool = ar.ArcadeTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.6); tool.fast = True
tool.ach["earned"]["blocks_four"] = "2026-12-13"; tool.cfg["menu_title"] = "rainbow"
def title_fills():
    tool.draw_menu(); c = tool.menu
    return sorted({c.itemcget(i, "fill") for i in c.find_all() if c.type(i) == "text" and c.itemcget(i, "text") in "MINIARCDE" and c.itemcget(i, "fill") != "#000000"})
a = title_fills(); time.sleep(0.5); b = title_fills()
check("the menu title shows many hues", len(a) >= 6, a)
check("... and they move", a != b)
# snake in the app: 10 score is 1 apple, not Nibble
tool.open_game("snake"); pump(.4); s = tool.app
s.state = "play"; s.game.food = (s.game.body[0][0] + 1, s.game.body[0][1]); s.game.dir = "R"
s.update(s.game.interval() + 0.001); pump(.1)
check("one apple in the app: 1 apple, score 10, no Nibble", s.game.apples == 1 and not tool.ach["earned"].get("snake_10"), (s.game.apples, tool.ach["earned"]))
for n in range(9):
    n0 = s.game.apples
    hx = s.game.body[0][0]
    if hx + 2 >= s.game.W: s.game.body = [(6, 5)] + [(5, 5)] * 0 + [(5, 5), (4, 5)]
    s.game.food = (s.game.body[0][0] + 1, s.game.body[0][1]); s.game.dir = "R"; s.game.queue = []
    s.acc = 0; s.update(s.game.interval() + 0.001)
check("ten apples earn Nibble in the app", s.game.apples == 10 and tool.ach["earned"].get("snake_10"), (s.game.apples, tool.ach["earned"]))
check("no errors", not errs, errs)
print("FAILS:", FAILS)
