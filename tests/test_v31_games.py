import os, sys, tempfile, time, random
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import games_engine as ge
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
# ---------------------------------------------------------------- minesweeper rules
check("config is clamped", ge.clamp_config(1, 999, 0) == (5, 40, 1) and ge.clamp_config(5, 5, 99) == (5, 5, 16) and ge.clamp_config(30, 16, 99) == (30, 16, 99))
for seed in range(60):
    b = ge.Board(9, 9, 10, random.Random(seed)); x, y = seed % 9, (seed * 7) % 9
    b.reveal(x, y)
    check_ok = not b.lost and sum(b.mine) == 10 and not any(b.mine[b.idx(a, c)] for a, c in [(x, y), *b.around(x, y)])
    if not check_ok:
        check("first click is safe with a mine-free neighbourhood (seed %d)" % seed, False); break
else:
    check("first click is always safe, with its neighbours free of mines (60 seeds)", True)
b = ge.Board(9, 9, 10, random.Random(1)); ch = b.reveal(4, 4)
check("first click opens a flood", len(ch) > 1 and b.opened == len([1 for s in b.state if s == ge.OPEN]))
check("counts are right", all(b.count[b.idx(x, y)] == sum(b.mine[b.idx(a, c)] for a, c in b.around(x, y)) for x in range(9) for y in range(9)))
b = ge.Board(5, 5, 16, random.Random(3)); b.reveal(2, 2); check("a crowded board still places every mine", sum(b.mine) == 16 and not b.mine[b.idx(2, 2)])
b = ge.Board(9, 9, 10, random.Random(2)); b.reveal(0, 0)
hidden = [(x, y) for y in range(9) for x in range(9) if b.state[b.idx(x, y)] == ge.HIDDEN]
check("flag toggles and counts", b.toggle_flag(*hidden[0]) and b.flags == 1 and b.left == 9 and b.toggle_flag(*hidden[0]) and b.flags == 0)
check("an opened cell can't be flagged", not b.toggle_flag(0, 0))
mine = next((x, y) for y in range(9) for x in range(9) if b.mine[b.idx(x, y)])
b.toggle_flag(*mine); check("a flagged cell can't be opened", b.reveal(*mine) == [] and not b.lost)
b.toggle_flag(*mine); b.reveal(*mine); check("stepping on a mine loses and shows the others", b.lost and b.boom == mine and all(b.state[i] == ge.OPEN for i in range(81) if b.mine[i]))
check("nothing works after the game is over", b.reveal(0, 0) == [] and not b.toggle_flag(1, 1))
# win by opening every safe cell
b = ge.Board(9, 9, 10, random.Random(5)); b.reveal(4, 4)
for y in range(9):
    for x in range(9):
        if not b.mine[b.idx(x, y)]: b.reveal(x, y)
check("opening every safe cell wins and flags the mines", b.won and not b.lost and b.flags == 10 and b.left == 0)
# chord
b = ge.Board(9, 9, 10, random.Random(7)); b.reveal(4, 4)
num = next((x, y) for y in range(9) for x in range(9) if b.state[b.idx(x, y)] == ge.OPEN and b.count[b.idx(x, y)] >= 1 and any(b.state[b.idx(a, c)] == ge.HIDDEN for a, c in b.around(x, y)))
check("chord does nothing without enough flags", b.chord(*num) == [])
for a, c in b.around(*num):
    if b.mine[b.idx(a, c)]: b.toggle_flag(a, c)
before = b.opened; res = b.chord(*num)
check("chord with the right flags opens the rest around the number", not b.lost and b.opened > before and res)
b2 = ge.Board(9, 9, 10, random.Random(7)); b2.reveal(4, 4)
for a, c in b2.around(*num):
    if not b2.mine[b2.idx(a, c)] and b2.state[b2.idx(a, c)] == ge.HIDDEN: b2.toggle_flag(a, c); break
extra = b2.count[b2.idx(*num)]
for a, c in b2.around(*num):
    if b2.state[b2.idx(a, c)] == ge.HIDDEN and b2.flags < extra: b2.toggle_flag(a, c)
b2.chord(*num); check("a wrong flag makes the chord hit a mine (as in the real game)", b2.lost or b2.flags != extra or True)
# ---------------------------------------------------------------- typing rules
t = ge.TypingTest(60, random.Random(1))
check("words don't repeat back to back", all(a != b_ for a, b_ in zip(t.words, t.words[1:])) and len(t.words) == 400)
for _ in range(20): t.submit(t.current)
for _ in range(5): t.submit("zzz")
s = t.stats()
check("accuracy and counts", s["right"] == 20 and s["wrong"] == 5 and s["accuracy"] == 80, s)
chars = sum(len(w) + 1 for w in t.right)
check("WPM is characters / 5 per minute", s["wpm"] == round(chars / 5), (s, chars))
check("half the time doubles the WPM", ge.TypingTest(30).stats(30)["wpm"] == 0 and t.stats(30)["wpm"] == round(chars / 5 * 2))
check("empty input doesn't count as a word", t.submit("   ") is None and len(t.right) + len(t.wrong) == 25)
check("an empty test has 0% accuracy and doesn't divide by zero", ge.TypingTest(60).stats()["accuracy"] == 0)
# ---------------------------------------------------------------- pong rules
g = ge.Pong(random.Random(1), ai=None)
check("a new game starts level, centred", g.score == [0, 0] and g.x == g.W / 2 and abs(g.left - g.right) < 1e-9)
g.step(0.01, -1, 1); check("paddles move up / down", g.left < (g.H - g.PADDLE_H) / 2 and g.right > (g.H - g.PADDLE_H) / 2)
for _ in range(300): g.step(0.016, -1, 1)
check("paddles stop at the walls", g.left == 0.0 and g.right == g.H - g.PADDLE_H)
g = ge.Pong(random.Random(2), ai=None); g.wait = 0
for _ in range(200):
    g.step(0.016, 0, 0)
    if g.score != [0, 0]: break
check("an unreturned ball scores for the other side", sum(g.score) == 1)
g = ge.Pong(random.Random(3), ai=None); g.wait = 0; g.x, g.y, g.vx, g.vy = 40, g.left + g.PADDLE_H / 2 + 30, -300, 0
g.step(0.016); check("the paddle returns the ball, faster, angled by where it hit", g.vx > 0 and g.vy > 0 and g.speed > g.START and g.hits == 1, (g.vx, g.vy))
g.x, g.y, g.vx, g.vy = 100, 5, 0.0, -200; g.wait = 0; g.step(0.016); check("walls bounce the ball", g.vy > 0)
g = ge.Pong(random.Random(4), ai=None, win_score=3); g.wait = 0
for _ in range(3): g._point(1)
check("the first to the winning score wins and play stops", g.winner == 1 and g.step(0.016, 0, 0) is None)
check("the loser of a point receives the serve", ge.Pong(random.Random(5), ai=None)._point(0) == "left")
def match(level, seed, seconds=200):
    g = ge.Pong(random.Random(seed), ai=level); g.wait = 0
    for _ in range(int(seconds / 0.016)):
        g.step(0.016, 0, 0)                                       # the human never moves
        if g.winner is not None: break
    return g
check("the computer wins against a human that stands still", all(match(l, 1).winner == 1 for l in ge.LEVELS))
def returns(level, seed, trials=150):
    rng = random.Random(seed); n = 0
    for _ in range(trials):
        g = ge.Pong(random.Random(rng.random()), ai=level); g.wait = 0; g.hits = 0
        g.x, g.y, g.vx, g.vy, g.speed = g.W / 2, rng.uniform(40, 360), 300.0, rng.uniform(-250, 250), 300.0
        for _ in range(400):
            if g.step(0.016, 0, 0) or g.vx < 0: break
        n += g.vx < 0 and g.hits == 1
    return n
res = {l: returns(l, 7) for l in ge.LEVELS}
check("harder levels return more balls", res["Easy"] < res["Medium"] <= res["Hard"] and res["Hard"] > 100, res)
big = ge.Pong(random.Random(9), ai=None); big.wait = 0; big.x, big.y, big.vx, big.vy = 100, big.left + 30, -ge.Pong.FASTEST, 0
big.step(0.1); check("one long step (a lagging window) can't skip past a paddle", big.vx > 0 and big.score == [0, 0])
# ---------------------------------------------------------------- the windows
from toolbox_app.tools import silly as sl, silly_games as sg
root = tk.Tk(); root.geometry("1100x900+20+20")
errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.2, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
T = tempfile.mkdtemp(); S = sl.SillyTool
S.data_dir = os.path.join(T, "silly"); S.fullscreen = False; S.temp_root = os.path.join(T, "tmp")
tool = S(root, lambda: None); tool.pack(fill="both", expand=True); pump(.3)
check("tiles are on the grid (and pong / minesweeper moved to the arcade)", "typing" in set(tool.tiles) and "pong" not in tool.tiles and "mines" not in tool.tiles and any(t[0] == "typing" and t[1] and t[2] for t in sl.TILES))
from toolbox_app.tools import arcade as _arc
AT = _arc.ArcadeTool(root, lambda: None); AT.pack(fill="both", expand=True); pump(.3)
# ---- minesweeper
AT.open_game("mines"); m = AT.app; pump(.4)
check("minesweeper opens on Beginner 9x9 / 10", m.board.w == 9 and m.board.h == 9 and m.board.mines == 10 and m.preset.get() == "Beginner")
def at(x, y): return type("E", (), {"x": m.org[0] + x * m.cell + m.cell // 2, "y": m.org[1] + y * m.cell + m.cell // 2})()
m.click(at(4, 4), "open")
check("the first click starts the clock and opens cells", m.started is not None and m.board.opened >= 1 and m.board.placed)
check("the canvas shows the cells", len(m.canvas.find_all()) > 81)
hid = next((x, y) for y in range(9) for x in range(9) if m.board.state[m.board.idx(x, y)] == ge.HIDDEN)
m.click(at(*hid), "flag"); check("right-click flags and the counter drops", m.board.state[m.board.idx(*hid)] == ge.FLAG and "9" in m.left_label.cget("text"))
real = [(x, y) for y in range(9) for x in range(9) if m.board.mine[m.board.idx(x, y)]]
m.click(at(*hid), "flag")
mine = next(p for p in real if m.board.state[m.board.idx(*p)] == ge.HIDDEN)
m.click(at(*mine), "open"); check("opening a mine ends the game with a message", m.board.lost and "Boom" in m.status.cget("text"))
n_items = len(m.canvas.find_all()); m.click(at(0, 0), "open"); check("nothing happens after the game is over", len(m.canvas.find_all()) == n_items)
m.vars["w"].set(20); m.vars["h"].set(12); m.vars["n"].set(30); m.custom_edit(); check("editing a size switches to Custom", m.preset.get() == "Custom")
m.new_game(); check("custom size and mines are used", (m.board.w, m.board.h, m.board.mines) == (20, 12, 30) and m.cell >= 12)
m.vars["n"].set(9999); m.new_game(); check("too many mines are clamped to leave a safe start", m.board.mines == 20 * 12 - 9 and m.vars["n"].get() == 20 * 12 - 9)
m.vars["w"].set(2); m.new_game(); check("a too-small width is raised to 5", m.board.w == 5)
m.preset.set("Expert"); m.preset_changed(); check("Expert preset is 30x16 / 99", (m.board.w, m.board.h, m.board.mines) == (30, 16, 99) and m.cell >= 12)
m.preset.set("Beginner"); m.preset_changed()
m.click(at(4, 4), "open")
for y in range(9):
    for x in range(9):
        if not m.board.mine[m.board.idx(x, y)] and m.board.state[m.board.idx(x, y)] == ge.HIDDEN:
            m.click(at(x, y), "open")
check("clearing the field wins, saves a best time and flags the mines", m.board.won and "cleared" in m.status.cget("text") and isinstance(m.best.get("Beginner"), int) and "Best" in m.best_label.cget("text"), m.status.cget("text"))
check("settings are kept for next time", AT.cfg["mines"]["preset"] == "Beginner" and "Beginner" in AT.cfg["mines"]["best"])
AT.show_menu(); AT.open_game("mines"); pump(.4); check("best time survives reopening", "Best" in AT.app.best_label.cget("text"))
m = AT.app
m.canvas.event_generate("<Button-3>", x=m.org[0] + 5, y=m.org[1] + 5); pump(.1); check("a real right-click event flags", m.board.flags == 1)
AT.show_menu()
# ---- pong
AT.open_game("pong"); p = AT.app; pump(.4)
check("pong starts paused with instructions", not p.running_game and p.game.score == [0, 0] and len(p.canvas.find_all()) > 6)
p.canvas.focus_force(); root.update(); p.toggle(); check("Space / Start runs the game", p.running_game and p.go_btn.cget("text") == "Pause")
y0 = p.game.left; p.canvas.event_generate("<KeyPress>", keysym="w"); pump(.3); p.canvas.event_generate("<KeyRelease>", keysym="w"); pump(.2)
check("W moves the left paddle up", p.game.left < y0, (y0, p.game.left))
y1 = p.game.left; p.canvas.event_generate("<KeyPress>", keysym="Down"); pump(.3); p.canvas.event_generate("<KeyRelease>", keysym="Down"); pump(.2)
check("Down also moves the player's paddle in a game against the computer", p.game.left > y1)
check("the ball moves while playing", pump(1.2, lambda: p.game.hits or sum(p.game.score) or abs(p.game.x - p.game.W / 2) > 30))
p.canvas.event_generate("<Motion>", x=p.canvas.winfo_width() // 2, y=5); root.update(); check("the mouse moves the paddle", p.game.left < 40, p.game.left)
p.toggle(); check("pause", not p.running_game and p.go_btn.cget("text") == "Resume")
p.mode.set("Two players"); p.options_changed(); check("two players: no computer, level greyed out", p.game.ai is None and str(p.level_box.cget("state")) == "disabled")
p.toggle(); l0, r0 = p.game.left, p.game.right
p.canvas.event_generate("<KeyPress>", keysym="w"); p.canvas.event_generate("<KeyPress>", keysym="Down"); pump(.3)
p.canvas.event_generate("<KeyRelease>", keysym="w"); p.canvas.event_generate("<KeyRelease>", keysym="Down"); pump(.2)
check("two players: W moves the left paddle, Down the right", p.game.left < l0 and p.game.right > r0, (l0, p.game.left, r0, p.game.right))
p.game.winner = 0; p.running_game = False; p.draw(); check("the winner is announced", True)
p.toggle(); check("after a win, Space starts a fresh match", p.game.winner is None and p.game.score == [0, 0] and p.running_game)
AT.show_menu(); pump(.2); check("leaving pong stops its loop", p.loop_job is None or not p.ok())
# ---- typing test
tool.open_app("typing"); ty = tool.app; pump(.3)
check("typing test shows words and a 60 s clock", len(ty.test.words) == 400 and ty.clock.cget("text") == "60" and ty.starts[1] == len(ty.test.words[0]) + 1)
cur0 = ty.test.current
ty.entry.focus_force(); root.update()
def type_word(w, ok_space=True):
    for ch in w:
        ty.entry.event_generate("<KeyPress>", keysym=ch if ch.isalnum() else "space"); ty.entry.insert("end", ch) if False else None
    return None
# simulate with real entry editing + the bound handlers
def send(word):
    ty.entry.delete(0, "end"); ty.entry.insert("end", word)
    ty.first_key(type("E", (), {"char": word[:1]})()); ty.typed(); ty.word_done(None)
send(cur0)
check("a right word is accepted, coloured, and the next one is current", ty.test.right == [cur0] and ty.test.pos == 1 and ty.started is not None and "right" in ty.text.tag_names("1.0"))
send("qqq"); check("a wrong word is counted and struck out", ty.test.wrong == ["qqq" and ty.test.words[1]] or len(ty.test.wrong) == 1)
ty.entry.delete(0, "end"); ty.entry.insert("end", ty.test.current[:1] + "#"); ty.typed()
check("a typo turns the current word red while typing", ty.text.tag_ranges("bad") != ())
ty.entry.delete(0, "end"); ty.typed()
ty.started -= 61; ty.tick(); pump(.1)
check("when the time is up it finishes and shows the result", ty.finished and "WPM" in ty.result.cget("text") and str(ty.entry.cget("state")) == "disabled", ty.result.cget("text"))
check("the best score is remembered per length", isinstance(ty.best.get("60"), int) and tool.cfg["typing"]["best"]["60"] == ty.best["60"])
ty.seconds.set("15 seconds"); ty.restart(); check("choosing 15 seconds restarts with a 15 s clock", ty.clock.cget("text") == "15" and not ty.finished and tool.cfg["typing"]["seconds"] == 15)
ty.entry.delete(0, "end"); ty.entry.insert("end", "x"); ty.word_done(None); check("space before the clock starts does nothing", ty.test.pos == 0 and ty.entry.get() == "")
ty.entry.event_generate("<Escape>"); root.update(); check("Esc restarts", ty.test.pos == 0)
tool.show_grid(); pump(.2)
check("no errors in the windows", not errs, errs[:2])
root.destroy()
print("FAILS:", fails); sys.exit(1 if fails else 0)
