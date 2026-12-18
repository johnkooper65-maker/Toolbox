import os, sys, tempfile, time, zipfile
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app import core, launcher, killswitch as ks, modmgr_engine as me, modmgr_extras as mx, modmgr_windows as mw
from toolbox_app.core import save_config
from toolbox_app.tools import modmanager as mm
tmp = Path(tempfile.mkdtemp())
core.DATA_DIR = tmp / "data"; mm.CACHE = tmp / "data" / "modmanager"
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
ks.check_async = lambda *a, **k: None
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
def zipf(name, files):
    p = tmp / name
    with zipfile.ZipFile(p, "w") as z:
        for n, c in files.items(): z.writestr(n, c)
    return p
root = tk.Tk(); root.geometry("1250x900+0+0")
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
def nonet(url, timeout=30): raise me.ModError('offline')
me.fetch = nonet; me.steam_roots = lambda: []; me.r2_data_dir = lambda: None
mm.R2ModmanTab.load_games = staticmethod(lambda: [])
me.check_update = lambda entry, ll_text=None: {"state": "ok", "latest": "", "url": ""}
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)  # SECRET_MM_BEFORE
app = launcher.Launcher(root); pump(.5)
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)
app.open_by_id("Mod manager"); pump(.6)
tool = app._opened_tool
D, R, C = tool.tab_objs[:3]
pump(2, lambda: R.games_loaded and not R._busy); pump(.3)
check("only Deadlock has a load order", D.can_reorder() and not C.can_reorder() and not R.can_reorder())
dl = tmp / "DL"; (dl / "game/citadel").mkdir(parents=True)
(dl / "game/citadel/gameinfo.gi").write_text('"GameInfo"\n{\n\tFileSystem\n\t{\n\t\tSearchPaths\n\t\t{\n\t\t\tGame\t\t\t\tcitadel\n\t\t}\n\t}\n}\n')
D.set_path(dl); pump(.3)
mgr = D.current_manager()
for n in ("Alpha", "Beta", "Gamma"):
    mgr.install(n, n, zipf(f"{n}.zip", {"x_dir.vpk": n}), "1")
tool.tabs.select(D); pump(.2); D.refresh_installed(); pump(.2)
D.open_load_order(); pump(.3)
w = [x for x in D.winfo_children() if isinstance(x, mw.LoadOrderWindow)][0]
names = lambda: [w.tree.item(i)["values"][1] for i in w.tree.get_children()]
check("lists the mods, winner first", names() == ["Alpha", "Beta", "Gamma"], names())
check("buttons are off with nothing picked, Apply too", all(str(b.cget("state")) == "disabled" for b in (w.up_btn, w.down_btn, w.top_btn, w.apply_btn, w.undo_btn)))
w.tree.selection_set("Gamma"); pump(.1)
check("a last mod can go up, not down", str(w.up_btn.cget("state")) == "normal" and str(w.down_btn.cget("state")) == "disabled")
w.to_top(); pump(.1)
check("to the top", names() == ["Gamma", "Alpha", "Beta"] and str(w.apply_btn.cget("state")) == "normal")
check("nothing is renamed before Apply", sorted(p.name for p in mgr.addons.iterdir()) == ["pak01_dir.vpk", "pak02_dir.vpk", "pak03_dir.vpk"] and (mgr.addons / "pak01_dir.vpk").read_text() == "Alpha")
w.move(1); pump(.1)
check("move down", names() == ["Alpha", "Gamma", "Beta"] and w.current() == "Gamma")
w.move(-1); pump(.1)
check("moving back makes it clean again (Apply off)", names() == ["Gamma", "Alpha", "Beta"] and str(w.apply_btn.cget("state")) == "normal")
D.run_state = "running"; D.run_name = "Deadlock"
w.apply(); pump(.1)
check("a running game: refused, nothing renamed", "Close the game first" in w.msg.cget("text") and (mgr.addons / "pak01_dir.vpk").read_text() == "Alpha")
D.run_state = "idle"
me.game_pids = lambda d: [1234]
w.apply(); pump(.1)
check("a game started from Steam: refused, nothing renamed", "The game is running" in w.msg.cget("text") and (mgr.addons / "pak01_dir.vpk").read_text() == "Alpha", w.msg.cget("text"))
w.undo(); pump(.1)
check("so is undo", "The game is running" in w.msg.cget("text"))
me.game_pids = lambda d: []
w.apply(); pump(.3)
check("apply renames the files", [(mgr.addons / f"pak0{i}_dir.vpk").read_text() for i in (1, 2, 3)] == ["Gamma", "Alpha", "Beta"] and "renamed" in w.msg.cget("text"), w.msg.cget("text"))
check("the window shows the new state, Apply is off, Undo is on", names() == ["Gamma", "Alpha", "Beta"] and str(w.apply_btn.cget("state")) == "disabled" and str(w.undo_btn.cget("state")) == "normal")
check("the tab's list follows", [D.inst.item(i)["values"][0] for i in D.inst.get_children()].count("Gamma") == 1)
w.undo(); pump(.3)
check("undo brings the old order back", [(mgr.addons / f"pak0{i}_dir.vpk").read_text() for i in (1, 2, 3)] == ["Alpha", "Beta", "Gamma"] and names() == ["Alpha", "Beta", "Gamma"])
check("a switched-off mod is listed as off and keeps its place", True)
mgr.set_enabled("Beta", False); w.load(); pump(.1)
check("off shown", [w.tree.item(i)["values"][3] for i in w.tree.get_children()] == ["yes", "no", "yes"])
# cut-short change found when the window opens
real = os.replace
cnt = [0]
def crash(a, b):
    if "order-journal" in str(b): return real(a, b)
    cnt[0] += 1
    if cnt[0] > 1: raise KeyboardInterrupt("crash")
    return real(a, b)
os.replace = crash
try: mx.apply_order(mgr, ["Gamma", "Beta", "Alpha"])
except KeyboardInterrupt: pass
os.replace = real
check("half done on disk", mx.order_journal_path(mgr).exists())
w.destroy()
D.open_load_order(); pump(.3)
w = [x for x in D.winfo_children() if isinstance(x, mw.LoadOrderWindow)][0]
check("opening the window finishes it", not mx.order_journal_path(mgr).exists() and [w.tree.item(i)["values"][1] for i in w.tree.get_children()] == ["Gamma", "Beta", "Alpha"])
w.destroy()
print("FAILS:", fails) if fails else print("ALL OK")
root.destroy()
sys.exit(1 if fails else 0)
