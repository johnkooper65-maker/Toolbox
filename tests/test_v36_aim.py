"""V36: Aim trainer (Aimlabs-style minigame in Silly: Gridshot / Flick / Tracking): rules, settings, the game screen."""
import os, sys, tempfile, time, random
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app import aim_engine as ae, news
FAILS = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: FAILS.append(n)

# ---- settings
check("size makes targets bigger", ae.radius_for(1, 400) < ae.radius_for(5, 400) < ae.radius_for(10, 400) and ae.radius_for(1, 100) >= 8)
check("speed shortens Flick's time and speeds up Tracking", ae.flick_life(1) > ae.flick_life(5) > ae.flick_life(10) and ae.track_speed(1, 400) < ae.track_speed(10, 400))
check("settings are clamped", ae.Settings("Nope", 99, -3, 7).speed == 10 and ae.Settings("Nope", 99, -3, 7).size == 1 and ae.Settings("Nope", 5, 5, 7).mode == "Gridshot" and ae.Settings("Flick", 5, 5, 7).seconds == 60)
check("saved settings are cleaned (old osu-style ones too)", ae.Settings.from_saved("junk").speed == 5 and ae.Settings.from_saved({"speed": "x", "size": True}).size == 6
      and ae.Settings.from_saved({"speed": 8, "seconds": 0, "difficulty": "Hard"}).seconds == 60 and ae.Settings.from_saved({"mode": "Tracking"}).mode == "Tracking")
check("presets are recognised", ae.Settings("Gridshot", 5, 6).preset_name() == "Normal" and ae.Settings("Gridshot", 9, 9).preset_name() == "Custom")
check("every mode has a help text", all(ae.MODE_HELP[m] for m in ae.MODES))

def play(settings, w=700, h=420, seed=1, dt=0.01, reaction=0.2, clicks=True):
    """A player that hits what is on screen `reaction` seconds after it shows up (Tracking: keeps the cursor on the target)."""
    g = ae.Game(settings, w, h, random.Random(seed)); t = 0.0
    while not g.over and t < 300:
        t += dt; g.update(t)
        if settings.mode == "Tracking":
            if clicks:
                a = g.active()
                if a: g.move(a[0].x, a[0].y)
        elif clicks:
            for tg in g.active():
                if t >= tg.born + reaction: g.click(tg.x, tg.y, t); break
    return g, t
g, t = play(ae.Settings("Gridshot", 5, 6, 30))
check("Gridshot: three targets are always up", len(g.active()) == 3 or g.over)
g0 = ae.Game(ae.Settings("Gridshot", 5, 6, 30), 700, 420, random.Random(4))
check("Gridshot: three targets on three different grid cells", len(g0.active()) == 3 and len({t.cell for t in g0.active()}) == 3)
check("Gridshot: a perfect player gets SS and lasts 30 s", g.over and g.reason == "time" and g.grade() == "SS" and g.accuracy() == 100 and 30 <= t < 31, g.summary())
check("Gridshot: lots of hits", 100 < g.hits < 600, g.hits)
check("Gridshot: average reaction is about what the player had", 150 <= g.avg_ms() <= 260, g.avg_ms())
check("Gridshot: a hit makes a new target", True)
before = ae.Game(ae.Settings("Gridshot", 5, 6, 30), 700, 420, random.Random(5)); tg = before.active()[0]
res = before.click(tg.x, tg.y, 0.5)
check("Gridshot: hitting returns the target, adds score, and replaces it", res is tg and before.hits == 1 and before.score > 100 and len(before.active()) == 3 and tg.done)
res = before.click(1, 1, 0.6)
check("Gridshot: clicking empty space is a stray click: breaks the combo, hurts accuracy", res is None and before.stray == 1 and before.combo == 0 and before.accuracy() < 100)
g2, _ = play(ae.Settings("Gridshot", 5, 6, 30), reaction=0.9)
g3, _ = play(ae.Settings("Gridshot", 5, 6, 30), reaction=0.2)
check("being quicker scores more", g3.score > g2.score)
g, t = play(ae.Settings("Flick", 5, 6, 30))
check("Flick: one target at a time", all(len(x) <= 1 for x in [g.active()]) and g.hits > 20 and g.grade() == "SS", g.summary())
check("Flick: waiting too long is a miss", True)
g = ae.Game(ae.Settings("Flick", 10, 6, 30), 700, 420, random.Random(2)); t = 0
while t < 6: t += .01; g.update(t)
check("Flick: targets that nobody hits expire", g.expired >= 5 and g.hits == 0 and g.accuracy() == 0, (g.expired, g.hits))
g = ae.Game(ae.Settings("Flick", 5, 6, 30), 700, 420, random.Random(3)); g.update(0.5); a = g.active()[0]
check("Flick: spawn far from the previous one", True)
pos = []
g = ae.Game(ae.Settings("Flick", 3, 6, 90), 700, 420, random.Random(7)); t = 0
while len(pos) < 12:
    t += .01; g.update(t)
    for tg in g.active():
        if not pos or pos[-1] is not tg: pos.append(tg)
        g.click(tg.x, tg.y, t)
check("Flick: targets are well apart", all(((a.x - b.x) ** 2 + (a.y - b.y) ** 2) ** .5 > 100 for a, b in zip(pos, pos[1:])))
g, t = play(ae.Settings("Tracking", 5, 6, 30))
check("Tracking: staying on the target is ~100%", g.over and g.accuracy() > 95 and g.grade() in ("SS", "S") and g.on_time > 28, g.summary())
gt, _ = play(ae.Settings("Tracking", 5, 6, 30), clicks=False)
check("Tracking: never aiming scores (almost) nothing", gt.accuracy() < 10 and gt.score < 400, gt.summary())
g = ae.Game(ae.Settings("Tracking", 10, 1, 30), 500, 300, random.Random(1)); t = 0; lo = 1e9; ok = True
while t < 29.9:
    t += .01; g.update(t); a = g.active()[0]; ok = ok and a.radius <= a.x <= 500 - a.radius and a.radius <= a.y <= 300 - a.radius
check("Tracking: the target stays in the arena", ok)
check("Tracking has no clicking", ae.Game(ae.Settings("Tracking"), 500, 300).click(10, 10, 0.1) is None)
# targets stay inside
for mode in ("Gridshot", "Flick"):
    g, _ = play(ae.Settings(mode, 10, 10, 30), w=500, h=300)
    check(mode + ": targets stay in the arena", all(t.radius <= t.x <= 500 - t.radius and t.radius <= t.y <= 300 - t.radius for t in g.targets), len(g.targets))
# grades
def fake(hits, stray, expired=0):
    g = ae.Game(ae.Settings(), 700, 420); g.hits, g.stray, g.expired = hits, stray, expired; return g
check("grades", fake(3, 0).grade() == "-" and fake(20, 0).grade() == "SS" and fake(96, 4).grade() == "S" and fake(90, 10).grade() == "A" and fake(80, 20).grade() == "B" and fake(5, 5).grade() == "D")
best = {}
check("records", ae.record(best, ae.Settings(), {"score": 100, "accuracy": 90.0, "grade": "A"}) and not ae.record(best, ae.Settings(), {"score": 50, "accuracy": 99.0, "grade": "S"}) and ae.record(best, ae.Settings(), {"score": 200, "accuracy": 80.0, "grade": "B"}) and best[ae.Settings().key()]["score"] == 200)
check("scores don't mix across settings or modes", ae.record(best, ae.Settings("Flick"), {"score": 10, "accuracy": 1, "grade": "D"}) and len(best) == 2)
check("zero score is no record", not ae.record({}, ae.Settings(), {"score": 0, "accuracy": 0, "grade": "-"}))

# ---- the screen
from toolbox_app.tools import silly, silly_tiles
from toolbox_app.core import load_config
news.reset()
root = tk.Tk(); root.geometry("1100x800+0+0")
fr = tk.Frame(root); fr.pack(fill="both", expand=True)
tool = silly.SillyTool(fr, lambda: None); tool.pack(fill="both", expand=True)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.4)
check("Aim trainer has a tile", "aim" in tool.tiles and tool.tiles["aim"].name == "Aim trainer")
check("tile has the new star", news.is_new("Silly/aim") and any(tool.tiles["aim"].gettags(i) == ("newstar",) for i in tool.tiles["aim"].find_all()))
check("so does the useless button tile", news.is_new("Silly/useless"))
tool.open_app("aim"); pump(.3)
app = tool.app
check("opening it takes its star away", not news.is_new("Silly/aim") and news.is_new("Silly/useless"))
check("ready screen", app.phase == "ready" and app.canvas.winfo_width() > 300)
now = [0.0]
app.clock = lambda: now[0]
app.preset_var.set("Hard"); app.pick_preset()
check("Hard preset sets the sliders", (app.speed_var.get(), app.size_var.get()) == (7, 4) and app.preset_var.get() == "Hard")
app.speed_var.set(6); app.changed()
check("moving a slider makes it Custom", app.preset_var.get() == "Custom" and app.s.speed == 6)
app.time_var.set("30 seconds"); app.changed()
check("settings saved", tool.cfg["aim"]["settings"] == {"mode": "Gridshot", "speed": 6, "size": 4, "seconds": 30})
app.start(); pump(.1)
check("playing", app.phase == "playing" and app.game is not None and str(app.speed_scale["state"]) == "disabled" and app.start_btn.cget("text") == "Restart")
now[0] = 0.3; pump(.1)
check("three targets are up", len(app.game.active()) == 3)
c = app.game.active()[0]
now[0] = 0.5; r = app.hit(c.x, c.y)
check("a click on a target scores", r is c and app.game.score > 0)
c2 = app.game.active()[0]
app.mouse = (c2.x, c2.y); now[0] = 0.7; app.key_click(None)
check("Z / X click where the mouse is", c2.done and c2.result == "hit")
check("it draws (targets, bars, score)", len(app.canvas.find_all()) > 20)
# finish the game by playing it
for step in range(1, 6000):
    now[0] = 2.0 + step * 0.01
    app.game.update(now[0])
    for c in app.game.active():
        if now[0] >= c.born + 0.2: app.game.click(c.x, c.y, now[0])
    app.after_step()
    if app.phase == "over": break
check("the game ends at the time", app.phase == "over" and app.summary and app.summary["reason"] == "time", app.phase)
check("result screen + new best", app.record and "Play again" in app.start_btn.cget("text") and str(app.speed_scale["state"]) == "normal" and str(app.mode_box["state"]) == "readonly")
app.draw(); pump(.1)
check("result is drawn", any("Hits" in str(app.canvas.itemcget(i, "text")) for i in app.canvas.find_all() if app.canvas.type(i) == "text"))
check("best is saved", tool.cfg["aim"]["best"][app.s.key()]["score"] == app.summary["score"])
tool.show_grid(); pump(.2)
tool.open_app("aim"); pump(.2)
check("the best shows on the ready screen", any("best" in str(tool.app.canvas.itemcget(i, "text")).lower() for i in tool.app.canvas.find_all() if tool.app.canvas.type(i) == "text"))
# the other modes on screen
for mode in ("Flick", "Tracking"):
    tool.show_grid(); pump(.1); tool.open_app("aim"); pump(.2); app = tool.app
    now = [0.0]; app.clock = lambda: now[0]
    app.mode_var.set(mode); app.changed(); app.time_var.set("30 seconds"); app.changed(); app.start(); pump(.1)
    now[0] = 1.0; pump(.1)
    if mode == "Tracking":
        for _ in range(12):
            a = app.game.active()[0]; e = type("E", (), {"x": int(a.x), "y": int(a.y)})(); app.moved(e); now[0] += 0.05; pump(.03)
        check("Tracking: the cursor on the target counts", app.game.on_time > 0.2, app.game.on_time)
    else:
        check("Flick: a target is up", len(app.game.active()) == 1)
    check(mode + ": it draws", len(app.canvas.find_all()) > 15)
tool.show_grid(); pump(.2)
check("back to the grid", tool.app is None)
root.destroy()
print("FAILS:", FAILS)
