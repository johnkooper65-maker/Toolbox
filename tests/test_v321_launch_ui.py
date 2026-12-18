import json, os, sys, tempfile, time, zipfile
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app import core, launcher, killswitch as ks, modmgr_engine as me, theme, system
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
def fake_fetch(url, timeout=30):
    if "Mod/Index" in url or "Util/Search" in url: return json.dumps({"_aMetadata": {"_nRecordCount": 0}, "_aRecords": []}).encode()
    if "experimental/community" in url: return json.dumps({"results": [], "pagination": {"next_link": None}}).encode()
    if "cyberstorm/listing" in url: return json.dumps({"count": 0, "results": []}).encode()
    raise me.ModError("no " + url)
me.fetch = fake_fetch; me.steam_roots = lambda: []; me.r2_data_dir = lambda: None
import types
mm.sys = types.SimpleNamespace(platform="win32")
root = tk.Tk(); root.geometry("1250x900+0+0")
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)  # SECRET_MM_BEFORE
app = launcher.Launcher(root); pump(.5)
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)
app.open_by_id("Mod manager"); pump(.6)
tool = app._opened_tool
D, R, C = tool.tab_objs[:3]
for t in (D, R, C): t.POLL_FIRST_MS = t.POLL_WAIT_MS = t.POLL_RUN_MS = 80
# ---- patches
started = []; state = {"pids": []}; killed = []
me.start_steam_game = lambda appid, args=(), **k: (started.append((appid, list(args))), "steam.exe")[1]
me.game_pids = lambda d, psutil_mod=None: list(state["pids"])
def fake_kill(pids, psutil_mod=None, wait=3.0): killed.append(list(pids)); state["pids"] = []; return len(pids)
me.kill_pids = fake_kill
asked = []
mm.messagebox.askyesno = lambda *a, **k: (asked.append(a), True)[1]
dl = tmp / "Deadlock"; (dl / "game/citadel").mkdir(parents=True); (dl / "game/citadel/gameinfo.gi").write_text("{\n\tGame\tcitadel\n\tGame\tcore\n}\n")
D.set_path(dl); pump(.2)
def mapped(b): return b.winfo_manager() == 'pack'
# ======== Deadlock tab: Start -> waiting -> running -> closed
check("buttons hidden at the start", not mapped(D.cancel_btn) and not mapped(D.kill_btn))
D.launch(); pump(.15)
check("Start asks Steam and shows Cancel launch (no Kill yet); Start is disabled", started and started[0][0] == me.DEADLOCK_STEAM if hasattr(me, "DEADLOCK_STEAM") else started)
check("waiting: Cancel visible, Kill hidden, Start disabled", D.run_state == "waiting" and mapped(D.cancel_btn) and not mapped(D.kill_btn) and str(D.launch_btn.cget("state")) == "disabled", (D.run_state,))
check("status says it is waiting", "Waiting" in D.status.cget("text") or "waiting" in D.status.cget("text").lower(), D.status.cget("text"))
state["pids"] = [4242]; pump(.6, lambda: D.run_state == "running")
check("the game appears: running, Kill visible, Cancel hidden", D.run_state == "running" and mapped(D.kill_btn) and not mapped(D.cancel_btn) and "is running" in D.status.cget("text"), (D.run_state, D.status.cget("text")))
state["pids"] = []; pump(.6, lambda: D.run_state == "idle")
check("the game closes: back to idle, buttons gone, Start enabled", D.run_state == "idle" and not mapped(D.kill_btn) and str(D.launch_btn.cget("state")) == "normal" and "was closed" in D.status.cget("text"), D.status.cget("text"))
# ---- Kill game
D.launch(); pump(.1); state["pids"] = [7]; pump(.6, lambda: D.run_state == "running")
D.kill_game(); pump(.4)
check("Kill game asks first, then stops it and is idle", asked and killed and killed[-1] == [7] and D.run_state == "idle" and not mapped(D.kill_btn), (killed, D.run_state))
check("and says so", "closed" in D.status.cget("text"), D.status.cget("text"))
# ---- Kill declined
D.launch(); pump(.1); state["pids"] = [8]; pump(.6, lambda: D.run_state == "running")
mm.messagebox.askyesno = lambda *a, **k: False; killed.clear(); D.kill_game(); pump(.2)
check("declining the question keeps the game running", D.run_state == "running" and not killed)
mm.messagebox.askyesno = lambda *a, **k: True
state["pids"] = []; pump(.5, lambda: D.run_state == "idle")
# ---- Cancel launch while waiting, game never appears
killed.clear(); D.CANCEL_GRACE = .5
D.launch(); pump(.15); D.cancel_launch(); pump(.1)
check("Cancel launch: cancelling is shown, button disabled", D.run_state == "cancelling" and mapped(D.cancel_btn) and str(D.cancel_btn.cget("state")) == "disabled")
pump(1.6, lambda: D.run_state == "idle")
check("after the grace time: launch cancelled, idle", D.run_state == "idle" and "cancelled" in D.status.cget("text").lower() and not mapped(D.cancel_btn), D.status.cget("text"))
# ---- Cancel, and Steam starts the game anyway during the grace time -> it is closed again
killed.clear(); D.CANCEL_GRACE = 1.2
D.launch(); pump(.15); D.cancel_launch(); state["pids"] = [55]; pump(.5)
check("a game that still appears after Cancel is closed again", killed and killed[-1] == [55], killed)
pump(2, lambda: D.run_state == "idle")
check("... and then it ends idle", D.run_state == "idle")
# ---- never starts
D.RUN_WAIT = .4; state["pids"] = []
D.launch(); pump(1.2, lambda: D.run_state == "idle")
check("never starting: a clear message, not 'Asking Steam' forever", D.run_state == "idle" and "did not start" in D.status.cget("text"), D.status.cget("text"))
# ---- can't watch processes
me.game_pids = lambda d, psutil_mod=None: None
D.launch(); pump(.5, lambda: D.run_state == "idle")
check("no process access: says so and doesn't hang", D.run_state == "idle" and "can't" in D.status.cget("text"), D.status.cget("text"))
me.game_pids = lambda d, psutil_mod=None: list(state["pids"])
# ---- Steam can't be asked
def boom(*a, **k): raise OSError("no steam")
me.start_steam_game = boom
D.launch(); pump(.2)
check("Steam error is shown and nothing is stuck", D.run_state == "idle" and "no steam" in D.status.cget("text"))
me.start_steam_game = lambda appid, args=(), **k: (started.append((appid, list(args))), "steam.exe")[1]
# ======== CrossWorlds shares it
cw = tmp / "CW"; (cw / "Content/Paks").mkdir(parents=True)
C.set_path(cw); pump(.2); started.clear(); C.launch(); pump(.15)
check("CrossWorlds tab has the same launch tracking", started and C.run_state == "waiting" and mapped(C.cancel_btn)); C.CANCEL_GRACE = .3; C.cancel_launch(); pump(2, lambda: C.run_state == "idle")
# ======== r2modman tab, a Lovely game (Balatro)
game = tmp / "steam" / "Balatro"; game.mkdir(parents=True)
prof = tmp / "r2" / "Balatro" / "profiles" / "Default"; prof.mkdir(parents=True)
bal = {"id": "balatro", "name": "Balatro", "steam_ids": ["2379780"], "folder": "Balatro", "steam_folder": "Balatro", "loader": "lovely", "steam_path": game, "on_pc": True}
R.games = [bal]; R.shown_games = [bal]; R.game_box.configure(values=["● Balatro"]); R.game_box.current(0)
R.profile_box.configure(values=["Default"]); R.profile_box.set("Default")
R.game_folder = lambda: prof.parent.parent
R.community = lambda: bal
check("R2 tab has the buttons", R.cancel_btn is not None and R.kill_btn is not None)
import shutil
R.game_folder = lambda: prof.parent.parent
R.status.configure(text="")
pkgs = []
me.ts_resolve = lambda ns, name, have=(), **k: [{"full_name": "Thunderstore-lovely", "namespace": "Thunderstore", "name": "lovely", "version": "0.10.0",
                                                 "dependencies": [], "download_url": "x", "description": "", "website": ""}]
def fake_dl(url, dest, progress=None):
    Path(dest).parent.mkdir(parents=True, exist_ok=True); shutil.copy2("/home/claude/t/vfix_lovely.zip", dest); pkgs.append(url)
me.download = fake_dl
started.clear(); state["pids"] = []
os.environ["APPDATA"] = str(tmp / "appdata")
(prof / "mods" / "SomeMod").mkdir(parents=True); (prof / "mods" / "SomeMod" / "main.lua").write_text("print(1)")
R.launch_modded(); pump(.1)
check("Lovely missing: Lovely is fetched from Thunderstore (status)", "Downloading" in R.status.cget("text") or pkgs, R.status.cget("text"))
pump(2, lambda: R.run_state == "waiting")
check("... then the game is started with the profile's mods folder", started and started[-1][0] == 2379780 or started and started[-1][0] == "2379780", started)
check("... Start args: none (Lovely reads %AppData%/<game>/Mods)", started and started[-1][1] == [], started)
check("... the profile's mods were copied into %AppData%/Balatro/Mods", (tmp / "appdata" / "Balatro" / "Mods" / "SomeMod" / "main.lua").is_file())
check("... winmm.dll was put next to the game", (game / "winmm.dll").is_file())
check("... Lovely is in the Installed list", any(m["id"] == "Thunderstore-lovely" for m in R.manager.installed()))
check("R2: Cancel launch visible while waiting; Start disabled", mapped(R.cancel_btn) and str(R.start_btn.cget("state")) == "disabled")
state["pids"] = [9]; pump(.6, lambda: R.run_state == "running")
check("R2: running -> Kill game visible", R.run_state == "running" and mapped(R.kill_btn))
R.kill_game(); pump(.3)
check("R2: Kill game works", R.run_state == "idle" and killed[-1] == [9])
# ---- a second start (loader already there) goes straight through, no download
pkgs.clear(); started.clear(); state["pids"] = []
R.launch_modded(); pump(.2)
check("loader present: no second download, game started", not pkgs and started and R.run_state == "waiting")
R.CANCEL_GRACE = .2; R.cancel_launch(); pump(1.5, lambda: R.run_state == "idle")
# ---- Balatro mods found on the Installed page
appdata = tmp / "AppData"; (appdata / "Balatro" / "Mods" / "Cryptid").mkdir(parents=True); (appdata / "Balatro" / "Mods" / "Cryptid" / "main.lua").write_text("x")
os.environ["APPDATA"] = str(appdata)
(prof / "mods" / "ByHand").mkdir(parents=True, exist_ok=True); (prof / "mods" / "ByHand" / "a.lua").write_text("x")
R.refresh_installed(); pump(.2)
names = [R.inst.item(i, "values")[0] for i in R.inst.get_children()]
check("Installed page lists the Balatro mods that were already there", "Cryptid (already installed)" in names and "ByHand (already installed)" in names, names)
check("and Lovely itself", any("lovely" in n.lower() for n in names), names)
# ---- other loaders still told plainly
gm = dict(bal, loader="melonloader"); R.community = lambda: gm
R.launch_modded(); pump(.1)
check("a MelonLoader game says what is supported", "BepInEx and Lovely" in R.status.cget("text"), R.status.cget("text"))
# ---- BepInEx game still goes through r2_prepare_launch
R.community = lambda: dict(bal, loader="bepinex", name="Risk", id="riskofrain2")
seen = []; me.r2_prepare_launch = lambda g, p: (seen.append((str(g), str(p))), ["--doorstop-enabled", "true"])[1]
started.clear(); R.launch_modded(); pump(.2)
check("BepInEx games still start as before (and are now watched)", seen and started and R.run_state == "waiting", (seen, started, R.run_state))
R.cancel_launch(); pump(1.5, lambda: R.run_state == "idle")
print("\nFAILS:", fails if fails else "none")
root.destroy(); sys.exit(1 if fails else 0)
