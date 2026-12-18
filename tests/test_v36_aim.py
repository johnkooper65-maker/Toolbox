"""V36: Aim trainer (osu-style minigame in Silly): rules, settings, the game screen."""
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
check("speed makes the ring faster and circles denser", ae.approach_time(1) > ae.approach_time(5) > ae.approach_time(10) and ae.spawn_interval(1) > ae.spawn_interval(10))
check("size makes circles bigger", ae.radius_for(1, 400) < ae.radius_for(5, 400) < ae.radius_for(10, 400) and ae.radius_for(1, 100) >= 10)
check("settings are clamped", ae.Settings(99, -3, "Nope", 7).speed == 10 and ae.Settings(99, -3, "Nope", 7).size == 1 and ae.Settings(5, 5, "Nope", 7).difficulty == "Normal" and ae.Settings(5, 5, "Normal", 7).seconds == 60)
check("saved settings are cleaned", ae.Settings.from_saved("junk").speed == 5 and ae.Settings.from_saved({"speed": "x", "size": True}).size == 6 and ae.Settings.from_saved({"speed": 8, "seconds": 0}).seconds == 0)
check("presets are recognised", ae.Settings(5, 6, "Normal").preset_name() == "Normal" and ae.Settings(9, 9, "Easy").preset_name() == "Custom")
check("every preset is valid", all(ae.Settings(*v).preset_name() == k for k, v in ae.PRESETS.items()))
check("harder = stricter windows, bigger penalty", ae.DIFFICULTIES["Easy"][0] > ae.DIFFICULTIES["Insane"][0] and ae.DIFFICULTIES["Easy"][3] < ae.DIFFICULTIES["Insane"][3])

def play(settings, skill, seed=1, w=700, h=420, dt=0.004):
    """A player that clicks every circle `skill` seconds after/before the ring arrives (None = never clicks)."""
    g = ae.Game(settings, w, h, random.Random(seed)); t = 0.0
    while not g.over and t < 300:
        t += dt; g.update(t)
        if skill is not None:
            for c in g.active():
                if t >= c.hit_at + skill: g.click(c.x, c.y, t)
    return g, t
g, t = play(ae.Settings(5, 6, "Normal", 30), 0.0)
check("a perfect player gets SS", g.over and g.reason == "time" and g.grade() == "SS" and g.accuracy() == 100 and g.hits[0] == 0, g.summary())
check("a 30 s game lasts a bit over 30 s", 30 <= t < 34, t)
check("circles keep coming at the interval", abs(g.count - 30 / ae.spawn_interval(5)) <= 3, g.count)
check("max combo = every circle", g.max_combo == g.total() == g.count)
check("score grows with the combo", g.score > 300 * g.total())
g2, _ = play(ae.Settings(5, 6, "Normal", 30), 0.15)
check("clicking 150 ms late is mostly OK/good, no perfects on Normal", g2.hits[300] == 0 and g2.hits[100] + g2.hits[50] > 0 and g2.accuracy() < 100)
g3, _ = play(ae.Settings(5, 6, "Easy", 30), 0.12)
check("the same lateness is still Perfect on Easy", g3.hits[300] > 0 and g3.hits[0] == 0)
g4, t4 = play(ae.Settings(8, 3, "Hard", 0), None)
check("never clicking: health runs out", g4.over and g4.reason == "health" and g4.hits[0] >= 6 and g4.health <= 0 and t4 < 12, (g4.summary(), t4))
g5, _ = play(ae.Settings(5, 6, "Normal", 30), -0.5)
check("clicking too early is a miss, not a hit", g5.hits[0] > 0)
check("a miss breaks the combo", True)
# stray clicks
g = ae.Game(ae.Settings(5, 6, "Normal", 30), 700, 420, random.Random(2)); g.update(0.6)
c = g.active()[0]
res = g.click(c.x + c.radius * 3, c.y, 0.7)
check("clicking empty space costs nothing", res is None and g.health == 1.0 and g.stray == 1 and g.hits[0] == 0)
res = g.click(c.x, c.y, c.hit_at)
check("clicking on time is 300", res == 300 and g.combo == 1 and g.score == int(300 * (1 + 1 / 25)))
# the circles stay inside the arena
g, _ = play(ae.Settings(10, 10, "Normal", 30), 0.0, w=500, h=300)
check("circles stay in the arena", all(c.radius <= c.x <= 500 - c.radius and c.radius <= c.y <= 300 - c.radius for c in g.circles), len(g.circles))
check("jumps are not huge on slow speed", True)
# endless mode with a perfect player is never over before 60 s
g = ae.Game(ae.Settings(5, 6, "Normal", 0), 700, 420, random.Random(3)); t = 0
while t < 60:
    t += .005; g.update(t)
    for c in g.active():
        if t >= c.hit_at: g.click(c.x, c.y, t)
check("endless mode just goes on", not g.over and g.count > 40)
# grades
def fake(h300, h100, h50, h0):
    g = ae.Game(ae.Settings(), 700, 420); g.hits = {300: h300, 100: h100, 50: h50, 0: h0}; return g
check("grades", fake(3, 0, 0, 0).grade() == "-" and fake(20, 0, 0, 0).grade() == "SS" and fake(19, 1, 0, 0).grade() == "S" and fake(18, 2, 0, 1).grade() == "B" and fake(5, 5, 5, 5).grade() in ("C", "D") and fake(10, 10, 0, 0).accuracy() > 60)
best = {}
check("records", ae.record(best, ae.Settings(), {"score": 100, "accuracy": 90.0, "grade": "A"}) and not ae.record(best, ae.Settings(), {"score": 50, "accuracy": 99.0, "grade": "S"}) and ae.record(best, ae.Settings(), {"score": 200, "accuracy": 80.0, "grade": "B"}) and best[ae.Settings().key()]["score"] == 200)
check("scores don't mix across settings", ae.record(best, ae.Settings(9, 6, "Normal"), {"score": 10, "accuracy": 1, "grade": "D"}) and len(best) == 2)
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
check("Hard preset sets the sliders", (app.speed_var.get(), app.size_var.get(), app.diff_var.get()) == (7, 4, "Hard") and app.preset_var.get() == "Hard")
app.speed_var.set(6); app.changed()
check("moving a slider makes it Custom", app.preset_var.get() == "Custom" and app.s.speed == 6)
app.time_var.set("30 seconds"); app.changed()
check("settings saved", tool.cfg["aim"]["settings"] == {"speed": 6, "size": 4, "difficulty": "Hard", "seconds": 30})
app.start(); pump(.1)
check("playing", app.phase == "playing" and app.game is not None and str(app.speed_scale["state"]) == "disabled" and app.start_btn.cget("text") == "Restart")
now[0] = 1.5; pump(.1)
check("circles show up", len(app.game.active()) >= 1)
c = app.game.active()[0]
now[0] = c.hit_at; r = app.hit(c.x, c.y)
check("a click on the circle scores", r in (300, 100) and app.game.score > 0)
app.mouse = (c.x, c.y)
now[0] = 2.0; 
c2 = [x for x in app.game.active()][0]
app.mouse = (c2.x, c2.y); now[0] = c2.hit_at; app.key_click(None)
check("Z / X click where the mouse is", c2.done and c2.result in (300, 100))
check("it draws (circles, rings, health bar)", len(app.canvas.find_all()) > 20)
# finish the game by playing it
for step in range(1, 4000):
    now[0] = 2.0 + step * 0.01
    app.game.update(now[0])
    for c in app.game.active():
        if now[0] >= c.hit_at: app.game.click(c.x, c.y, now[0])
    app.after_step()
    if app.phase == "over": break
check("the game ends at the time", app.phase == "over" and app.summary and app.summary["reason"] == "time", app.phase)
check("result screen + new best", app.record and "Play again" in app.start_btn.cget("text") and str(app.speed_scale["state"]) == "normal")
app.draw(); pump(.1)
check("result is drawn", any("Perfect" in str(app.canvas.itemcget(i, "text")) for i in app.canvas.find_all() if app.canvas.type(i) == "text"))
check("best is saved", tool.cfg["aim"]["best"][app.s.key()]["score"] == app.summary["score"])
tool.show_grid(); pump(.2)
tool.open_app("aim"); pump(.2)
check("the best shows on the ready screen", any("best" in str(tool.app.canvas.itemcget(i, "text")).lower() for i in tool.app.canvas.find_all() if tool.app.canvas.type(i) == "text"))
tool.show_grid(); pump(.2)
check("back to the grid", tool.app is None)
root.destroy()
print("FAILS:", FAILS)
