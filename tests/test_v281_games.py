import os, sys, tempfile, time, subprocess
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
from PIL import Image
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import core, gamesession as gs, gamewindows as gw, system, launcher, rpgm_library as rl
core.DATA_DIR = Path(tempfile.mkdtemp())
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
messagebox.showinfo = messagebox.showwarning = messagebox.showerror = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
W = Path(tempfile.mkdtemp())
# ---------------- notes engine
n = gs.Notes(W / "n")
check("no notes at first", n.list("g1") == [] and n.count("g1") == 0)
a = n.add("g1", "  first note ", now=100); b = n.add("g1", "second", now=200)
check("added, newest first", [x["text"] for x in n.list("g1")] == ["second", "first note"])
check("empty notes refused", n.add("g1", "   ") is None)
check("update", n.update("g1", a["id"], "changed") and n.list("g1")[1]["text"] == "changed")
check("clearing the text deletes", n.update("g1", a["id"], "") and n.count("g1") == 1)
check("delete", n.delete("g1", b["id"]) and n.count("g1") == 0 and not n.delete("g1", "nope"))
check("per game", n.add("g2", "x") and n.count("g2") == 1 and n.count("g1") == 0)
# ---------------- shots engine
sh = gs.Shots(W / "s")
f1 = sh.add("g1", Image.new("RGB", (40, 30), "red"), now=1000); f2 = sh.add("g1", Image.new("RGB", (40, 30), "blue"), now=1000)
check("two shots in the same second get different names", f1 != f2 and sh.count("g1") == 2)
check("listed newest first", sh.list("g1")[0].name > sh.list("g1")[1].name)
check("delete one", sh.delete("g1", f1) and sh.count("g1") == 1 and not sh.delete("g1", W / "x.png"))
# ---------------- a fake library (the real RPG one) + session
exe = W / "game" / "Game.exe"; exe.parent.mkdir(); exe.write_bytes(b"MZ")
lib = rl.Library(W / "lib"); lib.add_game(str(exe))
game = lib.games[str(exe)]
class P:                                                          # a fake process
    def __init__(s): s.rc = None; s.killed = False
    def poll(s): return s.rc
    def wait(s, timeout=None):
        while s.rc is None: time.sleep(.02)
    def kill(s): s.killed = True; s.rc = 1
    pid = 1
p = P()
changed = []
sess = gs.GameSession(p, game, lib, on_change=lambda: changed.append(1))
check("favorite toggles", sess.toggle_favorite() is True and lib.is_favorite(str(exe)) and sess.toggle_favorite() is False and len(changed) == 2)
path, became = sess.take_screenshot(shots=sh, grab=lambda: Image.new("RGB", (64, 48), "green"))
check("screenshot saved", path and path.exists() and sh.count(str(exe)) == 1)
check("first screenshot becomes the game's picture when it has none", became and lib.cover_file(str(exe)) is not None)
path2, became2 = sess.take_screenshot(shots=sh, grab=lambda: Image.new("RGB", (64, 48), "yellow"))
check("later screenshots leave the picture alone", path2 and not became2)
lib.clear_cover(str(exe))
check("a failed capture is handled", sess.take_screenshot(shots=sh, grab=lambda: None) == (None, False))
check("kill a fake process", sess.kill() and p.killed and not sess.running())
real = subprocess.Popen(["sleep", "30"]); check("kill a real process", gs.kill_process(real) and real.wait(5) is not None)
check("killing a finished process says no", gs.kill_process(real) is False and gs.kill_process(None) is False)
# ---------------- the launcher: tray session
class FakeTray:
    def __init__(s): s.calls = []; s.up = False
    def show(s, head="", items=(), game_items=None):
        s.calls.append(("show", list(game_items or []))); s.up = True; return True
    def update(s, head="", items=(), game_items=()): s.calls.append(("update", list(game_items)))
    def notify(s, m, t="Toolbox"): s.calls.append(("notify", m)); return True
    def hide(s): s.calls.append(("hide",)); s.up = False
system.tray_available = lambda: True
root = tk.Tk(); root.geometry("900x700+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    e = time.time() + t
    while time.time() < e: root.update(); time.sleep(.02)
pump(.5)
app.tray = FakeTray()
p1 = P(); changed.clear()
s1 = app.game_started(p1, game, lib, on_change=lambda: changed.append("c"))
pump(.1)
check("window went to the tray", root.state() == "withdrawn" and app.tray.up)
items = [x for x in app.tray.calls if x[0] == "show"][0][1]
labels = [i[0] if isinstance(i[0], str) else "fav" for i in items]
check("tray menu has the 4 quick actions", labels[1:] == ["Add a quick note to this game", "Kill the process of the game", "fav", "Take a screenshot"] and labels[0].startswith("Playing: "), labels)
check("favorite label follows the state", items[3][0](None) == "Add to favorites")
pump(1.2)
check("first launch shows the balloon", any(c[0] == "notify" and "right click me" in c[1] for c in app.tray.calls), app.tray.calls)
check("balloon only once", system.get_setting("game_tray_intro") is True)
# actions through the request queue
system.requests.put("game:fav"); pump(.6)
check("tray favorite works", lib.is_favorite(str(exe)) and "c" in changed)
check("fav label flips", items[3][0](None) == "Remove from favorites")
# screenshot through the queue with a fake grab
gs.capture_screen = lambda: Image.new("RGB", (50, 40), "purple")
gs.Shots.__init__.__defaults__ = (W / "s2",)
system.requests.put("game:shot"); pump(.6)
check("tray screenshot saved", gs.Shots(W / "s2").count(str(exe)) == 1 and any(c[0] == "notify" and "Screenshot saved" in c[1] for c in app.tray.calls))
system.requests.put("game:note"); pump(.4)
qn = [w for w in root.winfo_children() if isinstance(w, gw.QuickNote)]
check("quick note window opens", len(qn) == 1)
qn[0].notes = gs.Notes(W / "n2")
qn[0].text.insert("1.0", "remember to talk to the cat"); check("quick note saves", qn[0].save() and gs.Notes(W / "n2").count(str(exe)) == 1)
check("empty quick note is not saved", gw.QuickNote(root, game).save() is False)
# game ends -> window comes back
p1.rc = 0; pump(.8)
check("window is back when the game closes", root.state() == "normal" and any(c[0] == "hide" for c in app.tray.calls), root.state())
check("no active games", app.active_games() == [])
# second game: balloon not repeated; switch off the setting -> nothing happens
n_before = len([c for c in app.tray.calls if c[0] == "notify" and "right click me" in c[1]])
p2 = P(); app.game_started(p2, game, lib); pump(.9)
check("balloon not shown again", len([c for c in app.tray.calls if c[0] == "notify" and "right click me" in c[1]]) == n_before)
check("hidden again", root.state() == "withdrawn")
p2.rc = 0; pump(.8); check("back again", root.state() == "normal")
system.set_setting("game_tray", False)
p3 = P(); app.game_started(p3, game, lib); pump(.3)
check("switch off: the window stays", root.state() == "normal")
p3.rc = 0; pump(.5); check("session cleaned up", app.active_games() == [])
system.set_setting("game_tray", True)
# window already in the tray before the game: stays hidden afterwards, normal tray again
root.withdraw(); app.tray.calls.clear(); p4 = P(); app.game_started(p4, game, lib); pump(.2)
check("was already hidden: not shown at the end", True)
p4.rc = 0; pump(.8)
check("stays hidden with the normal tray menu", root.state() == "withdrawn" and any(c[0] == "show" and not c[1] for c in app.tray.calls), app.tray.calls)
root.deiconify()
# two games at once
pa, pb = P(), P(); app.game_started(pa, game, lib); app.game_started(pb, game, lib); pump(.2)
pa.rc = 0; pump(.6)
check("window stays hidden while another game runs", root.state() == "withdrawn" and len(app.active_games()) == 1)
pb.rc = 0; pump(.6)
check("shown when the last one closes", root.state() == "normal")
# ---------------- windows
root.deiconify(); pump(.2)
nw = gw.NotesWindow(root, game, notes=gs.Notes(W / "n3"))
check("notes window starts empty", nw.rows == [])
nid = nw.new_note(); pump(.2)
nw.text.delete("1.0", "end"); nw.text.insert("1.0", "boss weak to fire\nsecond line"); nw.flush()
check("note edited and saved", gs.Notes(W / "n3").list(str(exe))[0]["text"].startswith("boss weak to fire"))
nid2 = nw.new_note(); pump(.1)
check("two notes listed", len(nw.rows) == 2)
nw.delete_note(); check("note deleted", gs.Notes(W / "n3").count(str(exe)) == 1)
nw.destroy()
shw = gw.ShotsWindow(root, game, library=lib, shots=gs.Shots(W / "s2"), opener=lambda p: changed.append(("open", p))); pump(.3)
check("screenshots listed", len(shw.cells) == 1)
f = list(shw.cells)[0]; shw.select(f); shw.open_selected()
check("open uses the opener", changed[-1] == ("open", f))
check("use as picture", shw.use_as_cover() and lib.cover_file(str(exe)) is not None)
shw.delete_selected(); check("delete screenshot", gs.Shots(W / "s2").count(str(exe)) == 0)
shw.destroy()
print("ALL OK" if not fails else fails)
root.destroy()
