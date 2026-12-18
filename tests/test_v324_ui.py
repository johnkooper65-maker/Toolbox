import json, os, sys, tempfile, time, zipfile
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox, simpledialog
from pathlib import Path
from toolbox_app import core, launcher, killswitch as ks, modmgr_engine as me, modmgr_extras as mx, modmgr_windows as mw, theme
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
asked = []
messagebox.askyesno = lambda title, msg, **k: (asked.append((title, msg)), True)[1]
ASK = [None]
simpledialog.askstring = lambda *a, **k: ASK[0]
root = tk.Tk(); root.geometry("1250x900+0+0")
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
def nonet(url, timeout=30): raise me.ModError('offline')
me.fetch = nonet
me.steam_roots = lambda: []
me.r2_data_dir = lambda: None
mm.R2ModmanTab.load_games = staticmethod(lambda: [])
me.check_update = lambda entry, ll_text=None: {"state": "ok", "latest": "", "url": ""}
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)  # SECRET_MM_BEFORE
app = launcher.Launcher(root); pump(.5)
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)
app.open_by_id("Mod manager"); pump(.6)
tool = app._opened_tool
D, R, C = tool.tab_objs[:3]
pump(2, lambda: R.games_loaded and not R._busy); pump(.3)
gm = tmp / "GM"; gp = gm / "UNION/Content/Paks"; gp.mkdir(parents=True); (gp / "pakchunk0.pak").write_text("g")
C.set_path(gm); pump(.3)
mgr = C.current_manager()
for i, n in enumerate(["Sonic Skin", "Shadow Skin", "Track Pack"]):
    mgr.install(str(i), n, zipf(f"m{i}.zip", {f"{n.replace(' ', '')}_P.pak": f"p{i}" * (10 * (i + 1))}), "1.0")
    mgr.install(str(i), n, zipf(f"n{i}.zip", {f"{n.replace(' ', '')}_P.pak": f"q{i}" * (10 * (i + 1))}), "2.0")
tool.tabs.select(C); pump(.2); C.refresh_installed(); pump(.2)

# ---------------- kept versions window
check("buttons exist", hasattr(C, "open_backups"))
C.open_backups(); pump(.3)
w = [x for x in C.winfo_children() if isinstance(x, mw.BackupsWindow)][0]
check("window lists the three mods, biggest first", [w.tree.item(i)["values"][0] for i in w.tree.get_children()] == ["Track Pack", "Shadow Skin", "Sonic Skin"], [w.tree.item(i)["values"] for i in w.tree.get_children()])
check("head says how many and how big", "3 kept versions of 3 mods" in w.head.cget("text") and "up to" in w.head.cget("text"), w.head.cget("text"))
check("nothing picked: buttons off", str(w.put_btn.cget("state")) == "disabled" and str(w.del_btn.cget("state")) == "disabled")
w.tree.selection_set("0"); pump(.1)
check("versions of the picked mod show", len(w.ver.get_children()) == 1 and w.ver.item("0")["values"][1] == "1.0", w.ver.item("0")["values"] if w.ver.get_children() else None)
w.ver.selection_set("0"); pump(.1)
check("version buttons turn on", str(w.put_btn.cget("state")) == "normal" and str(w.del_btn.cget("state")) == "normal")
w.put_back(); pump(.3)
check("put back works and the window refreshes", mgr.store.get("2")["version"] == "1.0" and "is back at version 1.0" in w.msg.cget("text"), w.msg.cget("text"))
check("the version that was replaced is kept in turn", len(mx.list_backups(mgr, "2")) == 1 and mx.list_backups(mgr, "2")[0]["version"] == "2.0")
w.tree.selection_set("0"); pump(.1); w.ver.selection_set("0"); pump(.1)
w.delete_version(); pump(.2)
check("delete one version", not mx.list_backups(mgr, "2") and [w.tree.item(i)["values"][0] for i in w.tree.get_children()] == ["Shadow Skin", "Sonic Skin"], w.msg.cget("text"))
asked.clear()
w.tree.selection_set("0"); pump(.1)
w.delete_mod(); pump(.2)
check("delete all of one mod asks first, then does it", asked and asked[0][0] == "Delete kept versions" and not mx.list_backups(mgr, "1") and len(w.tree.get_children()) == 1)
asked.clear()
w.delete_all(); pump(.2)
check("delete all asks and empties", asked and asked[0][0] == "Delete all kept versions" and not w.tree.get_children() and "No earlier versions" in w.head.cget("text") and str(w.del_all_btn.cget("state")) == "disabled")
w.destroy()

# ---------------- profiles: code + start the game
mx.save_profile(mgr, "Only Sonic")
C.open_profiles(); pump(.3)
pw = [x for x in C.winfo_children() if isinstance(x, mw.ProfilesWindow)][0]
check("the start button is offered for a game the Toolbox can start", pw.start_btn.winfo_ismapped() and str(pw.start_btn.cget("state")) == "disabled")
pw.list.selection_set(0); pw.pick(); pump(.1)
check("buttons turn on with a profile picked", str(pw.start_btn.cget("state")) == "normal" and str(pw.copy_btn.cget("state")) == "normal")
pw.copy_code(); pump(.1)
code = pw.clipboard_get()
check("the code is on the clipboard", code.startswith("TBXP1:") and "is copied" in pw.msg.cget("text"), pw.msg.cget("text"))
ASK[0] = code; pw.import_code(); pump(.2)
check("importing adds it as a second profile", mx.profile_names(mgr) == ["Only Sonic", "Only Sonic 2"] and "Added the profile" in pw.msg.cget("text"), (mx.profile_names(mgr), pw.msg.cget("text")))
ASK[0] = "garbage"; pw.import_code(); pump(.1)
check("a bad code says so and adds nothing", "not a profile code" in pw.msg.cget("text") and len(mx.profile_names(mgr)) == 2)
ASK[0] = None; pw.import_code(); pump(.1)
check("cancelling adds nothing", len(mx.profile_names(mgr)) == 2)
# a profile that switches Shadow Skin off, then start
mgr.set_enabled("1", False); mx.save_profile(mgr, "Shadow off"); mgr.set_enabled("1", True)
pw.fill("Shadow off"); pump(.1)
started = []
C.start_game = lambda: started.append(1)
pw.switch_and_start(); pump(.3)
check("switch and start: mods switched, then the game started", not [m for m in mgr.installed() if m["id"] == "1"][0]["enabled"] and started == [1], started)
started.clear()
C.run_state = "running"; C.run_name = "Test game"
mgr.set_enabled("1", True)
pw.switch_and_start(); pump(.2)
check("a running game: nothing is switched, nothing started", [m for m in mgr.installed() if m["id"] == "1"][0]["enabled"] and not started and "Close the game first" in pw.msg.cget("text"), pw.msg.cget("text"))
C.run_state = "idle"
# a failing switch does not start the game
orig = mx.apply_profile
mx.apply_profile = lambda m, n: {"on": [], "off": [], "options": [], "failed": [("X", "boom")], "missing": [], "left": []}
pw.switch_and_start(); pump(.2)
mx.apply_profile = orig
check("a switch with a failure does not start the game", not started)
pw.destroy()
check("the other tabs also offer it", R.can_start_game() and D.can_start_game() and C.can_start_game())
# the real start_game of a Deadlock tab goes through launch
calls = []
D.begin_launch = lambda name, appid, args, gd: calls.append((name, appid))
D.start_game()
check("start_game uses the normal launch", calls and calls[0][0] == D.GAME_NAME, calls)
msgs = []
R.say = lambda t, p=False: msgs.append(t)
R.start_game()
check("R2 start_game without a game says what to do", msgs and "Pick a game" in msgs[0], msgs)

# ---------------- updates also update what a mod needs
dl = tmp / "DL"; (dl / "game/citadel").mkdir(parents=True)
(dl / "game/citadel/gameinfo.gi").write_text('"GameInfo"\n{\n\tFileSystem\n\t{\n\t\tSearchPaths\n\t\t{\n\t\t\tGame\t\t\t\tcitadel\n\t\t}\n\t}\n}\n')
M = me.Deadlock(dl, tmp / "x.json")
for i, (mid, deps) in enumerate((("Dev-Top", ["Dev-Mid-1.0.0"]), ("Dev-Mid", ["Dev-Base-1.0.0", "BepInEx-BepInExPack-5.4.2100"]), ("Dev-Base", []), ("Dev-Alone", []), ("Dev-Fresh", []))):
    M.store.put({"id": mid, "name": mid, "files": [], "enabled": True, "dependencies": deps})
ups = {"Dev-Top", "Dev-Mid", "Dev-Base", "Dev-Alone"}
has = lambda m: m["id"] in ups
byid = {m["id"]: m for m in M.installed()}
out = mx.with_dependency_updates(M, [byid["Dev-Top"]], has)
check("a mod's updates come after what it needs", [m["id"] for m in out] == ["Dev-Base", "Dev-Mid", "Dev-Top"], [m["id"] for m in out])
out = mx.with_dependency_updates(M, [byid["Dev-Top"], byid["Dev-Mid"], byid["Dev-Alone"]], has)
check("nothing twice, the order holds for all", [m["id"] for m in out] == ["Dev-Base", "Dev-Mid", "Dev-Top", "Dev-Alone"], [m["id"] for m in out])
ups.discard("Dev-Mid")
out = mx.with_dependency_updates(M, [byid["Dev-Top"]], has)
check("a needed mod without an update is not added (and the chain stops there)", [m["id"] for m in out] == ["Dev-Top"], [m["id"] for m in out])
M.store.put({"id": "Dev-Base", "name": "Dev-Base", "files": [], "enabled": True, "dependencies": ["Dev-Top-1.0.0"]})   # a loop
byid = {m["id"]: m for m in M.installed()}
ups.update({"Dev-Mid"})
out = mx.with_dependency_updates(M, [byid["Dev-Top"]], has)
check("a loop of needs does not hang", sorted(m["id"] for m in out) == ["Dev-Base", "Dev-Mid", "Dev-Top"])
# the tab: R2 expands, the others do not
R.manager = M
R.current_manager = lambda: M
R.updates = {"Dev-Top": {"state": "update", "latest": "2"}, "Dev-Mid": {"state": "update", "latest": "2"}, "Dev-Base": {"state": "update", "latest": "2"}}
got = R.expand_updates([byid["Dev-Top"]])
check("the Thunderstore tab adds what the mod needs", [m["id"] for m in got][-1] == "Dev-Top" and len(got) == 3, [m["id"] for m in got])
check("another tab leaves the list as it is", [m["id"] for m in D.expand_updates([{"id": "a"}])] == ["a"])
print("FAILS:", fails) if fails else print("ALL OK")
root.destroy()
sys.exit(1 if fails else 0)
