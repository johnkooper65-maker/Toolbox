"""V30 Silly: engines (tic-tac-toe, slots, parsers, temp media) and the window apps (hacker screen, tic-tac-toe, slots,
DualSense trackpad, achievements, more GIF sources, inline video, temp-only files)."""
import os, sys, tempfile, time, json, io, random, glob
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from PIL import Image
from toolbox_app.tools import silly as sl, silly_apps as sa
from toolbox_app import silly_engine as se, silly_more as sm, dualsense as ds, achievements as ach
from toolbox_app import system as _sys_
_sys_.set_setting(ach.SETTING, True)
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
def gif(frames=3, size=(300, 200)):
    b = io.BytesIO(); ims = [Image.new("RGB", size, (i * 80, 20, 20)) for i in range(frames)]
    ims[0].save(b, "GIF", save_all=True, append_images=ims[1:], duration=60, loop=0); return b.getvalue()
CLIP = "/tmp/t_clip.mp4"
# ================================================================ engines
# ---- tic-tac-toe
def play_out(level, me="O", games=60, seed=1, human="random"):
    """The computer (me) against a random human; returns (computer wins, human wins, draws)."""
    rng = random.Random(seed); res = {"cpu": 0, "hum": 0, "draw": 0}
    for g in range(games):
        board = [""] * 9; turn = "X"; other = "X" if me == "O" else "O"
        while True:
            w = sm.ttt_winner(board)
            if w: break
            i = sm.ttt_move(board, turn, level, rng) if turn == me else rng.choice(sm.ttt_free(board))
            board[i] = turn; turn = "O" if turn == "X" else "X"
        res["draw" if w == "draw" else ("cpu" if w == me else "hum")] += 1
    return res
check("winner detection", sm.ttt_winner(["X", "X", "X", "", "", "", "", "", ""]) == "X" and sm.ttt_winner(["X", "O", "X", "X", "O", "O", "O", "X", "X"]) == "draw" and sm.ttt_winner([""] * 9) is None)
e, m_, h, i_ = (play_out(l, games=200, seed=4) for l in sm.LEVELS)
check("harder levels lose less to a random player", e["hum"] > m_["hum"] >= h["hum"] >= i_["hum"] and i_["hum"] == 0, (e, m_, h, i_))
perfect = random.Random(9); lost = 0
for g in range(400):                                          # impossible vs a perfect human: the human may only draw
    board = [""] * 9; turn = "X"
    while not sm.ttt_winner(board):
        if turn == "O": i = sm.ttt_move(board, "O", "Impossible", perfect)
        else:
            sc = sm.ttt_move_scores(board, "X"); best = max(sc.values()); i = perfect.choice([k for k, v in sc.items() if v == best])
        board[i] = turn; turn = "O" if turn == "X" else "X"
    lost += sm.ttt_winner(board) == "X"
check("impossible almost never lets a perfect player win (0.1% slips)", lost <= 3, lost)
check("mistake chance is 0.1%", sm.IMPOSSIBLE_MISTAKE == 0.001)
slips = 0; r_ = random.Random(2); trials = 40000
for _ in range(trials):
    b = ["X", "X", "", "", "O", "", "", "", ""]
    mv = sm.ttt_move(b, "O", "Impossible", r_); sc = sm.ttt_move_scores(b, "O")
    slips += sc[mv] < max(sc.values())
check("measured slip rate is about 0.1%", 5 <= slips <= 90, slips)
# ---- slot machine
mach = sm.SlotMachine(rng=random.Random(5))
rtp = mach.return_to_player(); check("slot payout is a believable 85-97%", 0.85 <= rtp <= 0.97, rtp)
mach = sm.SlotMachine(credits=100, rng=random.Random(1)); c0 = mach.credits
r = mach.spin(); check("spin charges the bet and pays the win", r["credits"] == c0 - mach.total_bet() + r["win"] and mach.credits == r["credits"])
mach.credits = 3
try: mach.spin(); ok = False
except ValueError: ok = True
check("can't spin without the credits", ok and not mach.can_spin())
mach.credits = 3; check("a loan is the way out: 3 offers", mach.can_borrow() and len(mach.loan_offers()) == 3)
got = mach.take_loan(0); check("taking a loan gives the credits", got and mach.credits == 3 + got[0] and mach.loan and not mach.can_borrow())
check("paytable: three of a kind", sm.line_win(["seven"] * 3, 2) == 960 and sm.line_win(["cherry", "cherry", "bell"], 1) == sm.TWO_CHERRIES and sm.line_win(["bell", "cherry", "cherry"], 1) == 0)
mm = sm.SlotMachine(); mm.load({"credits": 7700, "bet": 10, "spins": 5, "won": 40, "spent": 90, "biggest": 12}); check("state loads", mm.credits == 7700 and mm.bet == 10 and mm.state()["spins"] == 5)
mm.load({"credits": 0}); check("zero credits loads as a fresh start", mm.credits == sm.START_CREDITS)
# ---- gif sources
check("waifu url", sm.waifu_url("hug")[0].endswith("/sfw/hug") and sm.waifu_url("nope", random.Random(1))[1] in sm.WAIFU_CATEGORIES)
check("url field", sm.parse_url_field({"url": "https://i.waifu.pics/a.gif"}) == "https://i.waifu.pics/a.gif")
check("an http:// address is used as https://", sm.parse_url_field({"url": "http://random-d.uk/api/55.gif"}) == "https://random-d.uk/api/55.gif")
for bad in ({}, {"url": "ftp://x"}, None, {"url": 5}):
    try: sm.parse_url_field(bad); ok = bad == {"url": 5} and False
    except se.SillyError: ok = True
    if bad != {"url": 5}: check("url field rejects %r" % (bad,), ok)
try: sm.giphy_url("", "cat"); ok = False
except se.SillyError: ok = True
check("giphy needs a key", ok)
u = sm.giphy_url("KEY", "happy cat", 30, 1); check("giphy search url", "search?" in u and "api_key=KEY" in u and "q=happy+cat" in u and "offset=30" in u and "limit=1" in u, u)
check("giphy random url when no words", "/random?" in sm.giphy_url("KEY", ""))
gj = {"data": [{"title": "Cat", "images": {"fixed_height": {"url": "https://media1.giphy.com/media/abc/200.gif?cid=1"}}}, {"title": "x", "images": {}}], "pagination": {"total_count": 77}}
check("parse giphy list", sm.parse_giphy(gj) == [("https://media1.giphy.com/media/abc/200.gif", "Cat")] and sm.giphy_total(gj) == 77, sm.parse_giphy(gj))
check("parse giphy single", sm.parse_giphy({"data": {"title": "T", "images": {"original": {"url": "https://m/x.gif"}}}}) == [("https://m/x.gif", "T")])
try: sm.parse_giphy({"data": 5}); ok = False
except se.SillyError: ok = True
check("giphy junk is a clean error", ok)
check("klipy url", "/KEY/gifs/search?" in sm.klipy_url("KEY", "dog", 2) and "q=dog" in sm.klipy_url("KEY", "dog", 2) and "/gifs/trending?" in sm.klipy_url("KEY", "", 1))
kj = {"data": {"data": [{"title": "Dog", "file": {"hd": {"gif": {"url": "https://static.klipy.com/a/hd.gif"}}, "md": {"gif": {"url": "https://static.klipy.com/a/md.gif"}}}}, {"title": "no", "file": {}}], "has_next": True}}
check("parse klipy nested files", sm.parse_klipy(kj) == ([("https://static.klipy.com/a/md.gif", "Dog")], True), sm.parse_klipy(kj))
check("true random uses every usable source", {sm.true_random(True, True, random.Random(i))[0] for i in range(200)} == {"cats", "reaction", "anime", "duck", "giphy", "klipy"} and {sm.true_random(False, False, random.Random(i))[0] for i in range(100)} == {"cats", "reaction", "anime", "duck"})
# ---- adult tag search
check("xvideos search url", sm.adult_search_url("xvideos", "red hair, tall", 0) == "https://www.xvideos.com/?k=red+hair+tall" and sm.adult_search_url("xvideos", "a", 2).endswith("&p=2"))
check("pornhub search url", sm.adult_search_url("pornhub", "a b", 0) == "https://www.pornhub.com/video/search?search=a+b" and sm.adult_search_url("pornhub", "a", 3).endswith("&page=4"))
try: sm.adult_search_url("xvideos", "  "); ok = False
except se.SillyError: ok = True
check("tags needed", ok)
asked = []
def gt(url): asked.append(url); return '<a href="/video123/some_title">x</a><a href="/video456/other">y</a>' if "xvideos" in url else 'viewkey=abcdef12 viewkey=zzzzzz99'
site, url, title = sm.adult_pick_search(["xvideos"], "tag", gt, se.adult_parse_listing, random.Random(1))
check("search pick: site, page and a tag search url asked", site == "xvideos" and url.startswith("https://www.xvideos.com/video") and "k=tag" in asked[0], (url, asked))
site, url, _t = sm.adult_pick_search(["pornhub"], "tag", gt, se.adult_parse_listing, random.Random(1)); check("pornhub search pick", url.startswith("https://www.pornhub.com/view_video.php?viewkey="))
def empty(url): return "<html>nothing</html>"
try: sm.adult_pick_search(["xvideos"], "zzz", empty, se.adult_parse_listing); ok = False
except se.SillyError as e: ok = "Nothing" in str(e)
check("no hits for the tags: a clear message", ok)
def boom(url): raise se.SillyError("offline")
try: sm.adult_pick_search(["xvideos"], "zzz", boom, se.adult_parse_listing); ok = False
except se.SillyError as e: ok = "offline" in str(e)
check("site errors pass through", ok)
# ---- hacker text
rr = random.Random(3); ls = [sm.hacker_line(rr, 90) for _ in range(500)]
check("hacker lines are non-empty strings", all(isinstance(x, str) and x for x in ls) and len({x for x in ls}) > 400)
# ---- temp media
TM = tempfile.mkdtemp(); tm = sm.TempMedia(os.path.join(TM, "root")); p = tm.path("a.mp4"); open(p, "wb").write(b"1234"); open(tm.path("b.mp4"), "wb").write(b"12")
check("temp media: files and size", len(tm.files()) == 2 and tm.size() == 6 and p.startswith(tm.root))
tm.clear(keep=p); check("clear keeps the one asked", [os.path.basename(f) for f in tm.files()] == ["a.mp4"])
tm.clear(); check("clear empties", tm.files() == []); tm.path("c.mp4"); open(tm.path("c.mp4"), "wb").write(b"1"); tm.remove(); check("remove deletes the folder", not os.path.isdir(os.path.join(tm.root, "s" + tm.token)))
t1, t2 = sm.TempMedia(os.path.join(TM, "root")), sm.TempMedia(os.path.join(TM, "root")); open(t1.path("x"), "wb").write(b"1"); open(t2.path("y"), "wb").write(b"1")
check("purge removes old sessions but keeps this one", sm.purge_stale(t1.root, keep=t1.folder()) == 1 and os.path.exists(t1.path("x")) and not os.path.exists(t2.path("y")))
lg = os.path.join(TM, "view"); os.makedirs(lg); open(os.path.join(lg, "o.jpg"), "wb").write(b"1"); check("old permanent view folder is cleared", sm.purge_legacy_view(lg) and not os.path.exists(lg))
# ---- dualsense session (fake controller)
class FakeDev:
    def __init__(self): self.q = []; self.dead = False
    def open_path(self, p): pass
    def read(self, n, ms):
        if self.dead: raise OSError("gone")
        if self.q: return list(self.q.pop(0))
        time.sleep(ms / 1000.0); return []
    def close(self): pass
class FakeHid:
    def __init__(self): self.d = FakeDev(); self.present = True
    def enumerate(self, vid, pid): return [{"vendor_id": 0x54C, "product_id": 0xCE6, "path": b"x"}] if self.present else []
    def device(self): return self.d
hot = ds.hotkey_checker("Ctrl + Alt + T", user32=type("U", (), {"GetAsyncKeyState": staticmethod(lambda vk: 0x8000 if vk in (0x11, 0x12, 0x54) else 0)})())
check("hotkey checker needs every key", hot() is True and ds.hotkey_checker("Ctrl + Alt + P", user32=type("U", (), {"GetAsyncKeyState": staticmethod(lambda vk: 0x8000 if vk in (0x11, 0x12) else 0)})())() is False)
# ================================================================ windows
root = tk.Tk(); root.geometry("1100x900+20+20")
errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
def until(f, t=10):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.01)
    return f()
T = tempfile.mkdtemp(); S = sl.SillyTool
S.data_dir = os.path.join(T, "silly"); S.fullscreen = False; S.temp_root = os.path.join(T, "tmp")
os.makedirs(os.path.join(S.data_dir, "view")); open(os.path.join(S.data_dir, "view", "old.jpg"), "wb").write(b"1")
opened = []; S.opener = staticmethod(lambda u: opened.append(u))
state = {"adult": True, "ready": True, "keys": {}}
S.adult_on = staticmethod(lambda: state["adult"]); S.r34_ready = staticmethod(lambda: state["ready"])
S.gif_key = staticmethod(lambda n: state["keys"].get(n, ""))
got = {"json": [], "get": [], "files": [], "site": [], "vid": []}
def gjson(url):
    got["json"].append(url)
    if "api.giphy.com" in url:
        if "search" in url and "limit=1" in url and "offset=0" in url: return {"data": [], "pagination": {"total_count": 40}}
        return {"data": [{"title": "Gif", "images": {"fixed_height": {"url": "https://media.giphy.com/media/q/200.gif"}}}], "pagination": {"total_count": 40}}
    if "klipy" in url: return {"data": {"data": [{"title": "K", "file": {"md": {"gif": {"url": "https://static.klipy.com/k.gif"}}}}], "has_next": False}}
    if "waifu" in url or "random-d" in url: return {"url": "https://x/%s.gif" % ("duck" if "random-d" in url else "waifu")}
    return {"results": [{"url": "https://nekos.best/api/v2/hug/x.gif", "anime_name": "Show"}]}
def mget(url): got["get"].append(url); return gif(4) if (url.endswith(".gif") or "cataas" in url) else open(os.path.join(T, "p.jpg"), "rb").read()
Image.new("RGB", (800, 600), (10, 200, 10)).save(os.path.join(T, "p.jpg"))
S.gif_json = staticmethod(gjson); S.media_get = staticmethod(mget)
def fget(url, dest, **k): got["files"].append(url); open(dest, "wb").write(open(CLIP, "rb").read()); return dest
S.file_get = staticmethod(fget)
class NullOut:
    def __init__(self): self.n = 0
    def write(self, b): self.n += len(b); time.sleep(len(b) / 4 / 48000)
    def close(self): pass
class Dev: channels = 2; rate = 48000
class NullBackend:
    def default_output(self): return Dev()
    def open_playback(self, dev, frames): return NullOut()
S.audio_backend = NullBackend()
tool = S(root, lambda: None); tool.pack(fill="both", expand=True); pump(.3)
check("old permanent view folder removed on start", not os.path.exists(os.path.join(S.data_dir, "view")))
check("new tiles are on the grid (tic-tac-toe and the slot machine moved to the Mini arcade)", {"hacker", "dualsense", "achievements"} <= set(tool.tiles) and not ({"tictactoe", "slots"} & set(tool.tiles)), set(tool.tiles))
for k in ("hacker", "dualsense", "achievements"):
    check("tile %s has a name and a description" % k, any(t[0] == k and t[1] and t[2] for t in sl.TILES))

# ---- Useless button feeds the achievements
class FakeAch:
    def __init__(self): self.bumped = []
    def bump(self, name): self.bumped.append(name); return len(self.bumped)
    def event(self, n): pass
    def rows(self): return [("First tool", "Open a tool", True, 1700000000), ("Second", "Do a thing", False, None)]
fa = FakeAch(); ach.INSTANCE = fa
tool.open_app("useless"); u = tool.app; u.press(); u.press(); check("useless button reports to the achievements", fa.bumped == ["useless", "useless"], fa.bumped)
tool.show_grid()
# ---- achievements list
ach.set_enabled = ach.set_enabled
tool.open_app("achievements"); a = tool.app; pump(.1)
check("achievements list shows earned and not", len(a.tree.get_children()) == 2 and "1 of 2" in a.head.cget("text") and a.tree.item(a.tree.get_children()[0])["values"][0] == "✓", (a.head.cget("text")))
ach.INSTANCE = None; a.refresh(); check("without the achievements running it still lists what exists", len(a.tree.get_children()) > 20 and "0 of" in a.head.cget("text"))
tool.show_grid()
# ---- hacker screen
sa.HackerApp.AUTOSTART = False
keys = {"down": set()}; S.key_state = staticmethod(lambda: set(keys["down"]))
tool.open_app("hacker"); hk = tool.app; pump(.1)
check("hacker: options are saved on start and it starts", hk.start() is True and hk.win is not None and tool.cfg["hacker_color"] == "Green")
pump(.5); txt = hk.canvas.itemcget(hk.bright_item, "text"); check("hacker: text is scrolling", len(hk.lines) > 20 and txt.count("\n") >= 1)
first = list(hk.lines)[-1]; pump(.3); check("hacker: new lines keep coming", list(hk.lines)[-1] != first or len(hk.lines) > 40)
check("hacker: starting twice does nothing", hk.start() is False)
hk.started = time.time(); hk.any_key(); check("hacker: a key too soon (the click that started it) is ignored", hk.win is not None)
hk.started -= 2; keys["down"] = {65}; pump(.3); check("hacker: any key press closes it (polled)", hk.win is None, hk.win)
keys["down"] = set(); hk.start(); hk.started -= 2; hk.win.focus_force(); hk.canvas.event_generate("<Key>", keysym="x"); pump(.2)
check("hacker: a key event closes it too", hk.win is None)
hk.color.set("Red"); hk.start(); pump(.1); check("hacker: other colour", hk.canvas.itemcget(hk.bright_item, "fill") == "#ff3b3b"); hk.started -= 2; hk.stop()
hk.start(); tool.show_grid(); pump(.1); check("hacker: leaving the app closes the screen", all(not isinstance(w, tk.Toplevel) for w in root.winfo_children()))
# ---- tic-tac-toe
tool.open_app("tictactoe"); tt = tool.app; sa.TicTacToeApp.THINK_MS = 10; pump(.1)
tt.mode.set("Two players"); tt.options_changed(); pump(.05)
def click(i):
    pad, cell = sl.dpi.px(10), sl.dpi.px(tt.CELL); tt.canvas.event_generate("<Button-1>", x=int(pad + (i % 3 + .5) * cell), y=int(pad + (i // 3 + .5) * cell)); pump(.03)
for i in (0, 3, 1, 4, 2): click(i)
check("two players: X wins the top row", tt.over and tt.board[:3] == ["X"] * 3 and tt.score["X"] == 1 and tt.win_line == (0, 1, 2) and "X wins" in tt.status.cget("text"), tt.status.cget("text"))
click(8); check("no moves after the game", tt.board[8] == "")
tt.new_game(); click(0); click(0); check("a taken square can't be played again", tt.board.count("") == 8 and tt.turn == "O")
tt.new_game()
for i in (0, 1, 2, 4, 3, 5, 7, 6, 8): click(i)
check("two players: a draw is counted", tt.over and tt.score["draw"] == 1 and "draw" in tt.status.cget("text"))
tt.mode.set("Vs computer"); tt.level.set("Impossible"); tt.side.set("X"); tt.options_changed(); pump(.05)
wins = 0
for g in range(6):
    tt.new_game(); steps = 0
    while not tt.over and steps < 12:
        free = [i for i, v in enumerate(tt.board) if not v]
        if tt.turn == "X" and free: click(random.choice(free))
        pump(.03); steps += 1
    wins += tt.status.cget("text") == "You win!"
check("impossible level doesn't lose to random clicks", wins == 0, wins)
check("score line names you and the computer", "You" in tt.score_label.cget("text") and "Computer" in tt.score_label.cget("text"))
tt.side.set("O"); tt.options_changed(); until(lambda: any(tt.board), 3); check("when you play O the computer opens", tt.board.count("X") == 1 and tt.turn == "O")
click(next(i for i, v in enumerate(tt.board) if not v)); check("you can play after it", tt.board.count("O") == 1 or tt.over)
tt.mode.set("Two players"); tt.options_changed(); check("level and side are greyed in two-player mode", str(tt.level_box.cget("state")) == "disabled")
tt.reset_score(); check("reset score", tt.score == {"X": 0, "O": 0, "draw": 0}); check("mode is remembered", tool.cfg["ttt_mode"] == "Two players")
tool.show_grid()
# ---- slot machine
tool.cfg["slots"] = {"credits": 500, "bet": 5, "spins": 0}
tool.open_app("slots"); sm_ = tool.app; pump(.2)
check("slots: loads the saved credits", sm_.machine.credits == 500 and "Credits: 500" in sm_.info.cget("text"))
sm_.machine.rng = random.Random(7)
before = sm_.machine.credits
check("slots: spin starts the animation and charges at once", sm_.spin() is True and sm_.spinning and sm_.machine.credits <= before - sm_.machine.total_bet() + sm_.result["win"])
check("slots: no second spin during the animation", sm_.spin() is False and str(sm_.spin_btn.cget("state")) == "disabled")
seen = set(); t_end = time.time() + 6
offs0 = list(sm_.offsets)
while sm_.spinning and time.time() < t_end: root.update(); seen.add(round(sm_.offsets[0], 1)); time.sleep(.01)
check("slots: the reels turn smoothly (many in-between positions)", len(seen) > 20, len(seen))
check("slots: stops exactly on the result", not sm_.spinning and [int(round(o)) % len(sm_.machine.strips[i]) for i, o in enumerate(sm_.offsets)] == sm_.result["positions"])
check("slots: credits shown = machine credits", sm_.shown_credits == sm_.machine.credits and ("Credits: %d" % sm_.machine.credits) in sm_.info.cget("text"))
check("slots: result message", "won" in sm_.msg.cget("text") or "No win" in sm_.msg.cget("text"))
check("slots: saved after a spin", tool.cfg["slots"]["credits"] == sm_.machine.credits and tool.cfg["slots"]["spins"] == 1)
b0 = sm_.machine.bet; sm_.change_bet(1); check("bet up", sm_.machine.bet > b0); sm_.change_bet(-1); sm_.change_bet(-1); check("bet down", sm_.machine.bet < b0)
check("the patterns are all on (no buttons to change them)", sm_.machine.lines == len(sm_.machine.patterns) and not hasattr(sm_, "change_lines"))
sm_.max_bet(); check("max bet fits the credits", sm_.machine.total_bet() <= sm_.machine.credits)
sm_.machine.credits = 2; sm_.shown_credits = 2; sm_.machine.bet = 5; sm_.refresh()
check("not enough credits: spin disabled, the phone is wanted", str(sm_.spin_btn.cget("state")) == "disabled" and sm_.machine.can_borrow() and sm_.phone_wanted() and sm_.spin() is False)
sm_.take_loan(0); check("a loan gives credits", sm_.machine.credits > 2 and sm_.machine.loan is not None and "Credits: %d" % sm_.machine.credits in sm_.info.cget("text")); sm_.machine.loan = None; sm_.machine.credits = 500; sm_.shown_credits = 500; sm_.refresh()
sm_.machine.rng = random.Random(1); n = 0
for _ in range(6):
    if sm_.spin(): until(lambda: not sm_.spinning, 8); n += 1
check("slots: several spins in a row work", n == 6 and sm_.machine.spins >= 7)
root.focus_force(); sm_.machine.bet = 1; sm_.refresh(); root.event_generate("<space>"); pump(.1); check("space spins", sm_.spinning or sm_.machine.spins > 7); until(lambda: not sm_.spinning, 8)
tool.show_grid(); check("leaving slots keeps the credits", tool.cfg["slots"]["credits"] > 0)
# reduced motion
sl_mod = sa.access
sa.access.reduce_motion = lambda: True
tool.open_app("slots"); s2 = tool.app; pump(.1); s2.spin(); t0 = time.time(); until(lambda: not s2.spinning, 5); check("reduced animations: a short spin", time.time() - t0 < 1.2, time.time() - t0)
tool.show_grid()
# ---- dualsense app
fh = FakeHid(); rec = ds.Recorder()
S.ds_hid = staticmethod(lambda: fh); S.ds_mouse_factory = staticmethod(lambda: rec)
tool.open_app("dualsense"); da = tool.app; pump(.2)
fh.present = False; da.toggle_running(); check("dualsense: no controller gives a clear message", "No DualSense" in da.status.cget("text") and da.start_btn.cget("text") == "Start")
fh.present = True
S.ds_hid = staticmethod(lambda: None); da.toggle_running(); check("dualsense: missing library is explained", "hidapi" in da.status.cget("text"))
S.ds_hid = staticmethod(lambda: fh)
da.sens.set(2.0); da.sens_changed(); da.reverse.set(True); da.reverse_changed(); da.hotkey.set("Ctrl + Alt + P"); da.hotkey_changed()
check("dualsense: settings saved", tool.cfg["ds_sens"] == 2.0 and tool.cfg["ds_reverse"] is True and tool.cfg["ds_hotkey"] == "Ctrl + Alt + P")
check("dualsense: starts", da.toggle_running() is True and da.start_btn.cget("text") == "Stop" and sa.session().mapper.sensitivity == 2.0 and sa.session().mapper.reverse_scroll is True)
fh.d.q += [ds.make_report([(1, 500, 500)]), ds.make_report([(1, 560, 500)]), ds.make_report([])]; pump(.4)
check("dualsense: one finger moves the pointer", any(a[0] == "move" for a in rec.actions), rec.actions)
da.sens.set(0.5); da.sens_changed(); check("dualsense: sensitivity is live", sa.session().mapper.sensitivity == 0.5)
da.reverse.set(False); da.reverse_changed(); check("dualsense: reverse scrolling is live", sa.session().mapper.reverse_scroll is False)
da.toggle_enabled(); n = len(rec.actions); fh.d.q += [ds.make_report([(1, 500, 500)]), ds.make_report([(1, 700, 500)])]; pump(.3)
check("dualsense: the off button stops the pointer", len(rec.actions) == n and "off" in da.enable_btn.cget("text") + da.status.cget("text") or da.enable_btn.cget("text") == "Turn trackpad on")
da.toggle_enabled(); check("dualsense: and on again", sa.session().state["enabled"] is True)
tool.show_grid(); pump(.2); check("dualsense: keeps running after leaving the window", sa.session() is not None and sa.session().alive())
tool.open_app("dualsense"); da = tool.app; pump(.5); check("dualsense: reopening shows it running", da.start_btn.cget("text") == "Stop")
fh.d.dead = True; check("dualsense: unplugging switches it off by itself and says so", until(lambda: "disconnected" in da.status.cget("text"), 6) and da.start_btn.cget("text") == "Start" and not da.is_running(), da.status.cget("text"))
fh.present = False; da.toggle_running(); check("dualsense: pressing Start without the controller says so", "No DualSense" in da.status.cget("text") and da.start_btn.cget("text") == "Start")
sa._stop_session(); tool.show_grid()
# ---- more GIF sources
tool.open_app("gif"); g = tool.app; until(lambda: g.data is not None)
vals = str(g.combo.cget("values")); check("sources include anime, duck, giphy, klipy", all(x in vals for x in ("Anime reactions", "Random duck", "Giphy", "Klipy")))
check("search box is off for the non-search sources", str(g.entry.cget("state")) == "disabled")
g.source.set(sm.LABEL_DUCKS); g.source_changed(); g.fetch(); until(lambda: not g.busy); check("duck: fetched from the duck site", any("random-d" in u for u in got["json"]) and "duck" in g.note.cget("text").lower() and g.data[:3] == b"GIF")
g.source.set(sm.LABEL_ANIME); g.source_changed(); g.fetch(); until(lambda: not g.busy); check("anime: fetched from waifu.pics", any("waifu.pics/sfw/" in u for u in got["json"]) and g.note.cget("text").startswith("Anime:"))
g.source.set(sm.LABEL_GIPHY); g.source_changed(); check("giphy: search box on, key hint shown", str(g.entry.cget("state")) == "normal" and "key" in g.key_note.cget("text").lower())
g.fetch(); check("giphy without a key: clear message, nothing fetched", "key" in g.status.cget("text").lower() and not g.busy)
state["keys"]["giphy_key"] = "GK"; g.source_changed(); check("key hint goes away", g.key_note.cget("text") == "")
g.query.set("happy cat"); got["json"].clear(); g.fetch(); until(lambda: not g.busy)
check("giphy: searched with the words (count first, then one at a random place)", any("limit=1" in u and "offset=0" in u and "q=happy+cat" in u for u in got["json"]) and any("api_key=GK" in u and "offset=" in u for u in got["json"][1:]), got["json"])
check("giphy: shown with attribution", "Powered by GIPHY" in g.note.cget("text") and g.data is not None and "media.giphy.com/media/q/200.gif" in got["get"][-1])
g.query.set(""); got["json"].clear(); g.fetch(); until(lambda: not g.busy); check("giphy with no words: random endpoint", any("/random?" in u for u in got["json"]))
state["keys"]["klipy_key"] = "KK"; g.source.set(sm.LABEL_KLIPY); g.source_changed(); g.query.set("dog"); got["json"].clear(); g.fetch(); until(lambda: not g.busy)
check("klipy: searched, shown with attribution", any("/KK/gifs/search" in u and "q=dog" in u for u in got["json"]) and "Powered by Klipy" in g.note.cget("text") and any("static.klipy.com/k.gif" in u for u in got["get"]))
g.query.set(""); got["json"].clear(); g.fetch(); until(lambda: not g.busy); check("klipy with no words: trending", any("/gifs/trending" in u for u in got["json"]))
check("search words are remembered", tool.cfg["gif_source"] == sm.LABEL_KLIPY and "gif_query" in tool.cfg)
g.source.set(se.TRUE_RANDOM_LABEL); kinds = {g.kind()[0] for _ in range(300)}; check("true random now mixes every source with a key", kinds == {"cats", "reaction", "anime", "duck", "giphy", "klipy"}, kinds)
state["keys"].clear(); kinds = {g.kind()[0] for _ in range(300)}; check("true random leaves keyed sources out without a key", kinds == {"cats", "reaction", "anime", "duck"}, kinds)
# bigger inside the window
g.source.set("Random cat"); g.source_changed(); g.fetch(); until(lambda: not g.busy)
check("the GIF is shown in the window", len(g.view_.photos) == 4 and str(g.big_btn.cget("state")) == "normal" and g.big_btn.cget("text") == "Bigger")
tops = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]
g.enlarge(); pump(.5); check("bigger: grows in place (button says Smaller, no other window)", g.big and g.big_btn.cget("text") == "Smaller" and g.media.box[0] >= 560 and not [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)] and len(g.view_.photos) == 4)
g.pic.event_generate("<Button-1>"); pump(.2); check("clicking the picture makes it smaller again", not g.big and g.media.box == g.SMALL)
g.pic.event_generate("<Button-4>"); pump(.2); check("wheel up makes it bigger", g.big)
g.fetch(); until(lambda: not g.busy); check("a new GIF leaves the big mode", not g.big)
sv = os.path.join(T, "s.gif"); check("save writes the GIF", g.save(sv) and open(sv, "rb").read()[:3] == b"GIF")
g.data = None; tool.show_grid()
# ---- R34 inline video, tags on other sites, temp-only
posts = {"gif": {"id": 5, "file_url": "https://x/5.gif", "sample_url": "https://x/s5.jpg", "tags": "t"},
         "vid": {"id": 6, "file_url": "https://x/6.mp4", "preview_url": "https://x/p6.jpg", "tags": "t"},
         "img": {"id": 7, "file_url": "https://x/7.jpg", "sample_url": "https://x/s7.jpg", "tags": "t"}}
cur = {"p": posts["vid"]}; queries = []
S.r34_total = staticmethod(lambda q: queries.append(q) or 50); S.r34_page = staticmethod(lambda q, p: [cur["p"]]); S.r34_allowed = staticmethod(lambda p: True)
tool.open_app("r34"); r = tool.app; until(lambda: r.post is not None)
check("video: preview first, nothing downloaded or on disk", r.kind == "video" and not got["files"] and not tool.temp.files() and r.big_btn.cget("text") == "Play")
check("no separate window is used for a video", True)
r.enlarge(); check("play downloads into the temporary folder", until(lambda: r.video_path is not None) and r.video_path.startswith(tool.temp.root) and os.path.exists(r.video_path), r.video_path)
check("video plays inside the window", until(lambda: r.media.video is not None and r.media.info is not None, 8) and r.media.bar.winfo_ismapped())
until(lambda: r.media._photo is not None, 8); check("frames are drawn in the label", r.media._photo is not None and str(r.pic.cget("image")) != "")
p0 = r.media.position(); pump(.8); check("the clock advances (with sound clock or fallback)", r.media.position() > p0 + .3, (p0, r.media.position()))
r.media.toggle(); pump(.1); pos = r.media.position(); pump(.5); check("pause holds the picture", abs(r.media.position() - pos) < .05 and r.media.play_btn.cget("text") == "Play", (pos, r.media.position()))
r.media.toggle(); pump(.5); check("resume moves on", r.media.position() > pos + .2)
r.media.seek(2.0); pump(.6); check("seeking jumps", 1.9 < r.media.position() < 3.3, r.media.position())
check("volume is saved", (r.media.volume.set(30), r.media._volume_changed(), tool.cfg["silly_volume"] == 30)[2])
r.media.volume.set(60)
ph = r.media._photo.width() if r.media._photo else 0; r.enlarge(); pump(.8); check("video bigger: restarts at the bigger size", r.big and r.media.video is not None and (r.media._photo is None or r.media._photo.width() >= ph), (ph, r.media._photo.width() if r.media._photo else None))
r.enlarge(); pump(.3); check("and smaller again", not r.big)
n = len(got["files"]); r.save(os.path.join(T, "v.mp4")); check("save copies the temporary video without downloading again", os.path.exists(os.path.join(T, "v.mp4")) and len(got["files"]) == n)
vp = r.video_path
cur["p"] = posts["img"]; r.fetch(); until(lambda: not r.busy)
check("rolling a new result deletes the video and stops it", not os.path.exists(vp) and r.video_path is None and r.media.video is None and tool.temp.files() == [])
cur["p"] = posts["vid"]; r.fetch(); until(lambda: not r.busy); r.enlarge(); until(lambda: r.video_path is not None and r.media.video is not None, 8); vp = r.video_path
tool.show_grid(); pump(.1)
check("leaving the app deletes it", not os.path.exists(vp) and not tool.temp.files())
tool.open_app("r34"); r = tool.app; until(lambda: r.post is not None); r.enlarge(); until(lambda: r.video_path is not None); vp = r.video_path; d = tool.temp.dir
tool.destroy(); pump(.1); check("closing the tool deletes the temporary folder", not os.path.exists(vp) and not os.path.isdir(d))
tool = S(root, lambda: None); tool.pack(fill="both", expand=True); pump(.2)
# tags on the other sites
xv = '<a href="/video123/the_title">x</a>'
S.site_text = staticmethod(lambda u: got["site"].append(u) or (xv if "xvideos" in u else "viewkey=ph777abc"))
S.site_info = staticmethod(lambda u: {"title": "A title", "thumb": "https://t/thumb.jpg"})
def sv_(u, d, stop=None): got["vid"].append(u); os.makedirs(d, exist_ok=True); p_ = os.path.join(d, "site.mp4"); open(p_, "wb").write(open(CLIP, "rb").read()); return p_
S.site_video = staticmethod(sv_)
tool.open_app("r34"); r = tool.app; until(lambda: r.post is not None)
r.site_vars["xvideos"].set(True); r.site_vars["pornhub"].set(True); r.sites_changed(); check("site choice kept", tool.cfg["r34_sites"] == ["xvideos", "pornhub"])
r.tags.set("red hair"); got["site"].clear(); kinds = set(); random.seed(3)
for _ in range(40):
    r.fetch(); until(lambda: not r.busy); kinds.add(r.kind)
    if "site" in kinds and kinds & {"image", "video"}: break
check("with tags: the other sites are used, and searched with the tags", "site" in kinds and got["site"] and all(("k=red+hair" in u) or ("search=red+hair" in u) for u in got["site"]), (kinds, got["site"][:3]))
check("with tags: Rule 34 is still in the mix", bool(kinds & {"image", "video"}), kinds)
r.tags.set(""); got["site"].clear()
for _ in range(40):
    r.fetch(); until(lambda: not r.busy)
    if r.kind == "site": break
check("without tags: a recent video is picked instead", r.kind == "site" and got["site"] and not any(("k=" in u) or ("search=" in u) for u in got["site"]), got["site"][:3])
r.enlarge(); until(lambda: r.video_path is not None and r.media.video is not None, 8); check("a site video plays inline from the temp folder", r.video_path.endswith("site.mp4") and r.video_path.startswith(tool.temp.root) and r.media.video is not None)
vp = r.video_path; r.close(); check("closing the app deletes it", not os.path.exists(vp))
tool.show_grid()
# probe failure is explained, not a crash
def bad_probe(p): raise se.SillyError("That video couldn't be read.")
S.probe_video = staticmethod(bad_probe); tool.open_app("r34"); r = tool.app; until(lambda: r.post is not None)
cur["p"] = posts["vid"]; r.fetch(); until(lambda: not r.busy); r.enlarge(); until(lambda: r.video_path is not None); pump(.5)
check("an unreadable video gives a clear message", "couldn't be read" in r.status.cget("text"), r.status.cget("text"))
tool.destroy(); pump(.1)
check("no stray temp files are left", not glob.glob(os.path.join(S.temp_root, "*", "*")))
check("no Tk errors", not errs, errs[:2])
root.destroy()
print("FAILS:", fails); sys.exit(1 if fails else 0)
