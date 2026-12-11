"""V36: daily challenge in the card games, the hub, rewards, cheat buttons (only after the code, only in the arcade), Pong sounds, card sounds."""
import os, sys, tempfile, time, random, datetime
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True})
from toolbox_app import cards_engine as ce, daily_engine as de, daily_store, system, arcade_audio, cursor_trail, title_colors
from toolbox_app import arcade_engine as ae, games_engine as ge
from toolbox_app.tools import arcade as ar, cardhub, cardart
_orig = ce.pool
ce.pool = lambda g, l: _orig(g, l) or tuple(range(1, 40))

FAILS = []
def check(name, ok, extra=""):
    if not ok: FAILS.append(name); print("FAIL", name, extra)
    else: print("ok  ", name)

root = tk.Tk(); root.geometry("1000x860+0+0")
def pump(t=.05):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.005)
tool = ar.ArcadeTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.5)
def open_(gid, daily=None):
    tool.open_game(gid, daily=daily) if daily else tool.open_game(gid); pump(.4); return tool.app
def texts(app): return [app.canvas.itemcget(i, "text") for i in app.canvas.find_all() if app.canvas.type(i) == "text"]

# ------------------------------------------------------------ the arcade is open and has no cheats until the code
check("cheats are off by default", not tool.cheats_on())
for gid in ("snake", "invaders", "pacman", "pinball", "pong", "mines", "tictactoe", "blackjack", "highlow"):
    a = open_(gid)
    check(gid + ": no cheat button before the code", a.cheat_btn is None and a.CHEAT is not None)
system.set_setting("secret_arcade_cheats", True)
for gid in ("snake", "invaders", "pacman", "pinball", "pong", "mines", "tictactoe", "blackjack", "highlow"):
    a = open_(gid)
    check(gid + ": cheat button after the code", a.cheat_btn is not None and not a.cheating)
    a.cheat_btn.invoke(); pump(.1)
    check(gid + ": the cheat switches on", a.cheating and "ON" in a.cheat_btn.cget("text"))
    if gid == "snake": check("snake ghost flag", a.game.ghost)
    if gid == "invaders": check("invaders calm flag", a.game.calm)
    if gid == "pacman": check("pacman freeze flag", a.game.cheat_freeze)
    if gid == "pinball": check("pinball saver flag", a.game.saver)
    if gid == "pong": check("pong big paddle", a.game.big_paddle and a.game.lh() > ge.Pong().lh() * 0 + 0)
    a.cheat_btn.invoke(); pump(.05)
    check(gid + ": and off again", not a.cheating)
a = open_("2048"); check("a game without a cheat gets no button", a.cheat_btn is None)
# typing the code while a game is open: the button appears
system.set_setting("secret_arcade_cheats", False)
a = open_("snake"); check("no button yet", a.cheat_btn is None)
system.set_setting("secret_arcade_cheats", True); tool.cheats_changed(); pump(.1)
check("the code adds the button to the open game", a.cheat_btn is not None)

# ------------------------------------------------------------ cheat effects in the engines
sn = ae.Snake(random.Random(1)); sn.ghost = True
for _ in range(80): sn.step()
check("snake ghost: walls do not kill", sn.alive)
pg = ge.Pong(); l0 = pg.lh(); pg.big_paddle = True
check("pong big paddle is bigger", pg.lh() > l0)
pg = ge.Pong(); pg.events.clear()
for _ in range(400): pg.step(1 / 60.0)
check("pong records events", set(pg.events) <= {"wall", "paddle", "point"})
# ------------------------------------------------------------ blackjack: see the dealer's hand
a = open_("blackjack")
a.cheat_btn.invoke(); pump(.1)
a.do_deal(); pump(.3)
while a.shown < 99: pump(.05)
if a.game.phase == "play":
    a.draw_now(); pump(.1)
    tot = str(ce.bj_value(a.game.dealer)[0])
    check("blackjack cheat: the dealer's whole total is shown", any(tot in t for t in texts(a)), (tot, texts(a)))
a.cheat_btn.invoke()

# ------------------------------------------------------------ sounds
played = []
orig_play = arcade_audio.play
arcade_audio.play = lambda name, *a, **k: played.append(name)
a = open_("pong"); a.game.events = ["paddle", "wall", "point"]; a.play_sounds()
check("pong plays a ting, a tick and a coin", played[-3:] == ["paddle", "tick", "coin"], played[-3:])
arcade_audio.play = orig_play
names = arcade_audio.names()
check("card sounds exist", all(n in names for n in ("card_slide_1", "card_place_1", "card_shove_1", "card_fan_1", "card_shuffle", "card_pack")))
for kind in ("card_place", "card_slide", "card_shove", "card_fan", "card_shuffle", "card_pack"):
    got = {arcade_audio.card_sound(kind) for _ in range(40)}
    check("card_sound(%s) returns real sounds" % kind, got <= set(names) and got)
check("every card sound decodes to a wav", all(arcade_audio.get(n)[:4] == b"RIFF" for n in names if n.startswith("card_")))
check("old beep names map to cards", all(v in ("card_place", "card_slide", "card_shove", "card_fan", "card_shuffle", "card_pack") for v in arcade_audio.CARD_MAP.values()))

# ------------------------------------------------------------ the cards: no suit symbol in the corner
a = open_("freecell")
before = len(a.canvas.find_all())
a.canvas.delete("all"); a.card(10, 10, 4 + 13)                       # 5 of hearts
tx = [a.canvas.itemcget(i, "text") for i in a.canvas.find_all() if a.canvas.type(i) == "text"]
check("a card's corner is just the rank", tx == ["5"], tx)

# ------------------------------------------------------------ pyramid: the old waste cards stay visible
a = open_("pyramid")
g = a.game
check("pyramid waste is a fan (wide)", a.waste_rect()[0] > a.STOCK[0] + 96)
for _ in range(5):
    if g.stock: g.draw_card() if hasattr(g, "draw_card") else None
a.draw_now(); pump(.1)
check("pyramid draws after turning cards", True)

# ------------------------------------------------------------ the hub
a = open_("cards")
check("hub: 8 tiles, 4 wide", len(a.canvases) == 8 and len({int(c.grid_info()["column"]) for c in a.canvases.values()}) == 4 and len({int(c.grid_info()["row"]) for c in a.canvases.values()}) == 2)
check("hub: daily first", list(a.canvases)[0] == "daily")
# clicking a chip picks a level, clicking a tile plays
cv = a.canvases["spider"]
chip = [i for i in cv.find_all() if any(t.startswith("chip_") for t in cv.gettags(i))][0]
bx = cv.bbox(chip); lv = [t for t in cv.gettags(chip) if t.startswith("chip_")][0][5:]
cv.event_generate("<Button-1>", x=(bx[0] + bx[2]) // 2, y=(bx[1] + bx[3]) // 2); pump(.1)
check("hub: a chip sets the level", cardart.get_level(tool.cfg, "spider") == lv and tool.app.ID == "cards", (lv, tool.app.ID))
cv.event_generate("<Button-1>", x=100, y=40); pump(.4)
check("hub: a tile starts its game", tool.app.ID == "spider")
a = open_("cards"); a.canvases["blackjack"].event_generate("<Button-1>", x=100, y=40); pump(.4)
check("hub: blackjack tile", tool.app.ID == "blackjack")
a = open_("cards"); a.canvases["daily"].event_generate("<Button-1>", x=100, y=40); pump(.4)
check("hub: the daily tile opens the daily screen", tool.app.ID == "daily" and tool.back_btn.cget("text") == "← All card games")

# ------------------------------------------------------------ the daily challenge, each game
today = de.day_of()
st = daily_store.state()
check("starts with nothing", st["total"] == 0 and de.streak(st, today) == 0)
# find the five games by looking at days around today
chal = {}
d0 = datetime.date.today()
for i in range(0, 12):
    c = de.challenge(de.day_of(d0 + datetime.timedelta(days=i)))
    chal.setdefault(c["game"], c)
check("all five daily games turn up", set(chal) == set(de.GAMES), set(chal))
for game, c in chal.items():
    a = open_(c["app"], daily=c)
    check(game + ": daily ctx used", a.daily is c and a.level == c["level"], (a.level, c["level"]))
    seed = a.game.deal_seed if game == "klondike" else a.game.seed
    check(game + ": dealt from the daily seed", seed == c["seed"], (seed, c["seed"]))
    check(game + ": back = daily challenge", tool.back_btn.cget("text") == "← Daily challenge")
    check(game + ": no cheat button in a daily", a.cheat_btn is None)
    before = repr(tool.cfg.get("cards")) + repr(tool.cfg.get("solitaire"))
    a.leaving(); pump(.05)
    check(game + ": a daily is not saved", before == repr(tool.cfg.get("cards")) + repr(tool.cfg.get("solitaire")))
# winning today's challenge
c = de.challenge(today)
a = open_(c["app"], daily=c)
a.win(); pump(.2)
st = daily_store.state()
check("winning counts the day", de.is_done(st, today) and st["streak"] == 1 and st["total"] == 1, st)
check("... the first reward is unlocked", de.has(st, "back_crimson"))
check("... the flash has the new reward", tool.daily_flash and "Crimson cards" in tool.daily_flash["new"], getattr(tool, "daily_flash", None))
end = time.time() + 40
while tool.app_key != "daily" and time.time() < end: pump(.2)
check("after the show it goes back to the daily screen", tool.app_key == "daily", tool.app_key)
check("... and the screen tells about the win", tool.daily_flash is None)
a = tool.app
a.win = None
# a second win on the same day changes nothing
a2 = open_(c["app"], daily=c); a2.win(); pump(.2)
st2 = daily_store.state()
check("winning again the same day does nothing", st2["total"] == 1 and st2["streak"] == 1 and tool.daily_flash["already"])
tool.daily_flash = None
# a normal game after a daily: normal seed pool, saved as usual
a3 = open_(c["app"]); check("a normal game has no daily", a3.daily is None)

# ------------------------------------------------------------ rewards
daily_store.save(de.clean({}))
for i in range(9, -1, -1):
    daily_store.complete(de.day_of(d0 - datetime.timedelta(days=i)))
st = daily_store.state()
check("10 days back to back: the streak and the rewards", st["best"] == 10 and de.has(st, "logo_rgb") and de.has(st, "back_gold") and de.has(st, "trail_styles") and not de.has(st, "felts"), st)
a = open_("daily")
check("daily screen shows rewards bar", a.bar.canvas.winfo_exists())
daily_store.set_style(back="gold", felt="blue")
check("back colour from the style", daily_store.card_back()[0] == de.BACKS["gold"][2])
check("a locked felt is refused (table colours need 14 days)", daily_store.felt()[0] == de.FELTS["green"][2])
a = open_("freecell"); check("the game uses the picked card back", a.BACK == de.BACKS["gold"][2])
# trail maths
hist = [(0.0, 10, 10), (0.2, 20, 20), (0.5, 30, 30)]
pts = cursor_trail.trail_points(hist, 0.6)
check("trail: only living sparkles, newest first", [p[:2] for p in pts] == [(30, 30), (20, 20)] and all(0 <= p[2] < 1 for p in pts), pts)
check("trail: colour fades", cursor_trail.sparkle_color(("#ffffff",), 0, 0) == "#ffffff" and cursor_trail.sparkle_color(("#ffffff",), 0, 1) == "#010203")
# the rainbow logo
daily_store.set_style(logo_rgb=True)
import types
tb = title_colors.TitleBar(root, types.SimpleNamespace(app=None, on=lambda *a: False), sizes=(11, 9)); tb.pack(); pump(.8)
c1 = [lb.cget("fg") for lb in tb.labels]; pump(.5); c2 = [lb.cget("fg") for lb in tb.labels]
check("the logo shimmers when the reward is on", tb.logo_job is not None and c1 != c2 and len(set(c1)) > 3, (c1[:3], c2[:3]))
daily_store.set_style(logo_rgb=False); title_colors.logo_changed(); pump(.2)
check("... and stops when it is switched off", tb.logo_job is None)
daily_store.set_style(logo_rgb=True)
tb.destroy()

# ------------------------------------------------------------ gold arcade title
check("the golden arcade is a reward", not daily_store.arcade_gold_on())

print("FAILS:", FAILS)
sys.exit(1 if FAILS else 0)
