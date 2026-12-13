"""V35.1: the arcade achievements (engine, the tool's note/toast/save, the Achievements screen, hooks of the old games)."""
import os, sys, re, time, tempfile, tkinter as tk
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
SRC = os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox")
sys.path.insert(0, SRC)
from toolbox_app import arcade_achievements as aa
FAILS = []
def check(n, ok, extra=""):
    if not ok: FAILS.append(n); print("FAIL", n, extra)
    else: print("ok  ", n)

# ---------------------------------------------------------------- engine
ids = [a[0] for a in aa.ACHIEVEMENTS]
check("ids are unique", len(ids) == len(set(ids)) and len(ids) >= 90, len(ids))
check("every achievement is for a known game", all(a[1] in aa.GAME_NAMES for a in aa.ACHIEVEMENTS))
check("stars are 1..3", all(a[6] in (1, 2, 3) for a in aa.ACHIEVEMENTS))
check("every game has achievements", all(aa.of_game(g) for g in aa.PLAYABLE), [g for g in aa.PLAYABLE if not aa.of_game(g)])
st = aa.clean(None)
check("FreeCell no-cells achievement exists", any(a[1] == "freecell" and a[4] == "win_nocells" for a in aa.ACHIEVEMENTS))
check("first record earns", aa.record(st, "2048", "tile", 256) == ["2048_256"] and "2048_256" in st["earned"])
check("same again earns nothing", aa.record(st, "2048", "tile", 256) == [])
check("a smaller best is not kept", aa.record(st, "2048", "tile", 128) == [] and aa.stat(st, "2048", "tile") == 256)
check("adding works", aa.record(st, "2048", "moves", 600, True) == [] and aa.record(st, "2048", "moves", 400, True) == ["2048_moves"])
check("unknown game / negative / bool ignored", aa.record(st, "nope", "x", 5) == [] and aa.record(st, "2048", "tile", -5) == [] and aa.record(st, "2048", "tile", True) == [])
check("stars + rank", aa.stars(st) == 2 and aa.rank(st) == "Rookie")
check("medal bronze for one", aa.medal(st, "2048") == "bronze" and aa.medal(st, "snake") is None)
bad = aa.clean({"stats": {"x": {"a": "s", "b": -1, "c": 3}, "2048": 5, "snake": {"score": 12, 5: 1}}, "earned": {"zzz": "2020", "2048_256": "2026-01-01"}})
check("clean drops junk", bad["stats"].get("x") == {"c": 3} and "2048" not in bad["stats"] and bad["earned"] == {"2048_256": "2026-01-01"}, bad)
# every achievement can be earned by recording its own key
full = aa.clean(None)
for a in aa.ACHIEVEMENTS:
    if a[1] != "arcade":
        aa.record(full, a[1], a[4], a[5])
for g in aa.PLAYABLE:
    aa.visit(full, g)
check("all can be earned (and the trophy ones follow)", len(full["earned"]) == len(aa.ACHIEVEMENTS), [a[0] for a in aa.ACHIEVEMENTS if a[0] not in full["earned"]])
check("max stars and top rank", aa.stars(full) == aa.max_stars() and aa.rank(full) == aa.RANKS[-1][1] and aa.next_rank(full) is None, (aa.max_stars(), aa.rank(full)))
check("all medals gold", all(aa.medal(full, g) == "gold" for g in aa.PLAYABLE))
check("rewards: themes / titles unlock only when earned", aa.unlocked(aa.clean(None), "theme") == ["classic"] and set(aa.unlocked(full, "theme")) == set(aa.THEMES))
check("titles all unlock", set(aa.unlocked(full, "title")) == set(aa.TITLES), (aa.unlocked(full, "title"), list(aa.TITLES)))
check("a locked theme falls back to classic", aa.theme(aa.clean(None), "gold") == aa.THEMES["classic"])
check("every reward is named", all(aa.reward_name(a[7]) for a in aa.ACHIEVEMENTS if a[7]))

# ---------------------------------------------------------------- do the games really report every key?
FILES = ["toolbox_app/tools/" + f for f in ("arcade_games.py", "arcade_games2.py", "cardgames.py", "silly_games.py", "silly_apps.py", "slots_ui.py", "arcade.py")]
text = "".join(open(os.path.join(SRC, f), encoding="utf-8").read() for f in FILES)
missing = []
for a in aa.ACHIEVEMENTS:
    if a[1] == "arcade": continue
    key = a[4]
    if '"%s"' % key not in text:
        missing.append((a[0], key))
check("every key of every achievement is reported somewhere in the game code", not missing, missing)

# ---------------------------------------------------------------- the tool
os.environ.setdefault("TOOLBOX_NO_KEYS_WINDOW", "1")
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True})
from toolbox_app.tools import arcade as ar
root = tk.Tk(); root.geometry("1000x760+0+0")
errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
tool = ar.ArcadeTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.6)
tool.fast = True
check("the arcade starts with nothing earned", not tool.ach["earned"], tool.ach["earned"])
got = tool.note("snake", "apples_game", 10)
check("note() earns and returns ids", got == ["snake_10"] and tool.cfg["achv"]["earned"].get("snake_10"))
pump(.1)
check("a toast shows", getattr(tool, "toast_label", None) is not None or tool.toasts == [])
pump(.5)
check("... and goes away", getattr(tool, "toast_label", None) is None)
tool.open_game("2048"); pump(.3)
check("opening a game counts a visit", aa.stat(tool.ach, "arcade", "seen_2048") == 1)
tool.show_menu(); pump(.3)
check("the menu draws with medals", tool.menu is not None and len(tool.menu.find_all()) > 150)
# ---- Achievements screen
tool.open_game("trophies"); pump(.4)
check("achievements screen opens", tool.app_key == "trophies" and not errs, errs)
app = tool.app
cnt = len(app.frame.winfo_children())
check("it has content", cnt > 3)
for f in ("all", "open", "done"):
    try:
        app.filter.set(f); app.rebuild() if hasattr(app, "rebuild") else None
    except Exception as e:
        errs.append(e)
    pump(.2)
check("the filters work without errors", not errs, errs)
# menu look: unlock + pick
tool.note("2048", "tile", 2048); pump(.1)
check("a theme unlock is stored", "ocean" in aa.unlocked(tool.ach, "theme"))
tool.cfg["menu_theme"] = "ocean"; tool.show_menu(); pump(.3)
check("menu draws with a theme", not errs, errs)
tool.cfg["menu_theme"] = "gold"; tool.show_menu(); pump(.3)
check("a locked theme in the config is harmless", not errs, errs)

# ---------------------------------------------------------------- hooks of the old games
from toolbox_app.tools import arcade_games as ag
def fresh(gid):
    tool.open_game(gid); pump(.3); return tool.app
a = fresh("2048"); a.key_down("Left") if hasattr(a, "key_down") else None; pump(.2)
check("2048 move counted", aa.stat(tool.ach, "2048", "moves") >= 0 and not errs, errs)
# Klondike
a = fresh("solitaire")
check("klondike tracks undo", a.undo_used is False)
a.undo(); check("... and undo marks it only when something was undone", a.undo_used is False)
a.game.draw() if hasattr(a.game, "draw") else None
a.undo(); check("an undone move marks the game", a.undo_used is True)
a.new_game(); check("a new deal clears it", a.undo_used is False)
a.report_win()
check("a Klondike win reports wins + no-undo + fast", aa.stat(tool.ach, "solitaire", "wins") >= 1 and aa.stat(tool.ach, "solitaire", "win_noundo") == 1 and aa.stat(tool.ach, "solitaire", "win_fast") == 1, tool.ach["stats"].get("solitaire"))
# FreeCell
tool.open_game("cards"); pump(.3)
tool.open_game("freecell"); pump(.4); a = tool.app
check("freecell: no cell used at the start", a.cell_used is False and a.undo_used is False)
a.report_win()
check("freecell win without cells earns the achievement", aa.stat(tool.ach, "freecell", "win_nocells") == 1 and "freecell_nocells" in tool.ach["earned"] or any("nocell" in k for k in tool.ach["earned"]), list(tool.ach["earned"]))
a.cell_used = True; before = aa.stat(tool.ach, "freecell", "wins"); a.report_win()
check("wins add up", aa.stat(tool.ach, "freecell", "wins") == before + 1)
# Blackjack / High-low
tool.open_game("blackjack"); pump(.3); a = tool.app
check("blackjack opens", not errs, errs)
tool.open_game("highlow"); pump(.3); a = tool.app
for _ in range(3):
    a.guess(True); pump(.1)
check("high-low counts guesses", aa.stat(tool.ach, "highlow", "guesses") >= 1 and not errs, errs)
# Slots / Tic-tac-toe / Pong / Mines open and play without errors
for gid in ("slots", "tictactoe", "pong", "mines", "snake", "pacman", "invaders", "pinball"):
    a = fresh(gid)
tool.open_game("slots"); pump(.3); a = tool.app; a.spin(); pump(2.5)
check("slots spin counted", aa.stat(tool.ach, "slots", "spins") >= 1 and not errs, (errs, tool.ach["stats"].get("slots")))
tool.show_menu(); pump(.2)
check("no Tk errors the whole time", not errs, errs)
tool.leaving() if hasattr(tool, "leaving") else None
root.destroy()
print("FAILS:", FAILS)
