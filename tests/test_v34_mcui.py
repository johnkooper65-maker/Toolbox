"""34: the Minecraft tab starts the game itself (Start game), the loader version of a profile, Play settings, and picking several
mods at once (Ctrl / Shift click) in the Installed list."""
import os, sys, tempfile, time, json
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["USERPROFILE"] = os.environ["HOME"]; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox")); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tkinter as tk
from tkinter import messagebox
from pathlib import Path
from toolbox_app import core, launcher, killswitch as ks, mc_engine as mc, mc_launch as ml, mc_ui, modmgr_engine as me
from toolbox_app.core import save_config, load_config
from toolbox_app.tools import modmanager as mm
import mcfake
tmp = Path(tempfile.mkdtemp())
core.DATA_DIR = tmp / "data"; mm.CACHE = tmp / "data" / "modmanager"
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
ks.check_async = lambda *a, **k: None
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
asked = []
ANSWER = [True]
messagebox.askyesno = lambda title, msg, **k: (asked.append((title, msg)), ANSWER[0])[1]
messagebox.showwarning = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: asked.append(("info", a))
messagebox.showerror = lambda *a, **k: asked.append(("error", a))
root = tk.Tk(); root.geometry("1250x900+0+0")
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
me.steam_roots = lambda: []
me.r2_data_dir = lambda: None
mm.R2ModmanTab.load_games = staticmethod(lambda: [])
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)  # SECRET_MM_BEFORE
app = launcher.Launcher(root); pump(.5)
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)
app.open_by_id("Mod manager"); pump(.6)
tool = app._opened_tool
M = tool.tab_objs[3]
tool.tabs.select(M); pump(.4)
M.POLL_FIRST_MS, M.POLL_WAIT_MS, M.POLL_RUN_MS = 40, 40, 40

def wins(cls):
    return [c for c in M.winfo_children() if isinstance(c, cls)]

# ---------------- the buttons
def texts(w):
    out = []
    for c in w.winfo_children():
        if isinstance(c, tk.Button): out.append(c.cget("text"))
        out += texts(c)
    return out
t = texts(M)
check("the header has Start game, Play settings, Loader version and Open profile folder", all(x in t for x in ("Start game", "Play settings...", "Loader version...", "Open profile folder")), t[:20])
M.launch(); pump(.1)
check("Start game without a profile says what to do", "profile" in M.status.cget("text").lower() and M.run_state == "idle", M.status.cget("text"))
check("the Loader version button is off without a profile", str(M.lv_btn.cget("state")) == "disabled")

# ---------------- a profile with a loader version (the real dialog asks for it)
LV = ["47.10.0", "47.3.0", "47.1.0"]
ml.loader_versions = lambda loader, mcv: list(LV) if loader == "forge" else ["0.16.0", "0.15.11"]
win = []
orig_wait = M.wait_window
def fake_wait(w):
    root.update()
    entries = list(w.winfo_children()[0].winfo_children())
    name = next(c for c in entries if isinstance(c, tk.Entry)); name.insert(0, "Forged")
    combos = [c for c in entries if c.winfo_class() == "TCombobox"]
    combos[0].current(1)                                        # Forge
    pump(.6, lambda: "1.20.1" in list(combos[1]["values"]))
    combos[1].set("1.20.1"); combos[1].event_generate("<<ComboboxSelected>>")
    pump(.8, lambda: list(combos[2]["values"]) == LV)
    win.append((len(combos), list(combos[2]["values"]), combos[2].get()))
    next(c for c in w.winfo_children()[1].winfo_children() if c.cget("text") == "Create").invoke()
M.wait_window = fake_wait
M.new_profile(); pump(.4)
M.wait_window = orig_wait
check("the New profile window has a loader version list with the newest picked", win and win[0][0] == 3 and win[0][1] == LV and win[0][2] == "47.10.0", win)
mgr = M.current_manager()
check("the profile remembers the loader version", mgr is not None and mgr.name == "Forged" and mgr.loader_version == "47.10.0" and "(47.10.0)" in M.where_label.cget("text"), M.where_label.cget("text"))
check("the Loader version button is on now", str(M.lv_btn.cget("state")) == "normal")

# ---------------- going back to an older loader version
M.open_loader_version(); pump(.6)
w = wins(mc_ui.LoaderVersionWindow)[-1]
pump(.8, lambda: w.versions)
check("the window lists the versions, the newest and this profile's marked", w.versions == LV and "(newest)" in w.list.get(0) and "(this profile)" in w.list.get(0), [w.list.get(i) for i in range(3)])
w.list.selection_clear(0, "end"); w.list.selection_set(2); w.use_selected(); pump(.4)
check("an older version can be picked (downgrade)", mc.MCProfile(mgr.root).loader_version == "47.1.0" and "47.1.0" in M.status.cget("text") and "(47.1.0)" in M.where_label.cget("text"), (mc.read_profile(mgr.root), M.status.cget("text")))
M.news_checked.clear(); M.check_loader_news(); pump(.8, lambda: "newer" in M.status.cget("text"))
check("the tab says a newer one is out", "47.10.0" in M.status.cget("text") and "newer" in M.status.cget("text"), M.status.cget("text"))
M.open_loader_version(); pump(.6)
w = wins(mc_ui.LoaderVersionWindow)[-1]
pump(.8, lambda: w.versions); w.use_newest(); pump(.3)
check("and the newest can be picked again (upgrade)", mc.MCProfile(mgr.root).loader_version == "47.10.0")

# ---------------- Play settings
M.open_play_settings(); pump(.4)
ps = wins(mc_ui.PlaySettingsWindow)[-1]
check("it starts out not signed in, offline", "Not signed in" in ps.acc_label.cget("text") and str(ps.out_btn.cget("state")) == "disabled")
ps.mem_var.set("8192"); ps.args_var.set("-Dfoo=1"); ps.name_var.set("Joey Cool!"); ps.app_var.set("my-app-id")
check("save works", ps.save() and mc.MCProfile(mgr.root).memory_mb == 8192 and mc.MCProfile(mgr.root).java_args == "-Dfoo=1")
check("the player name is cleaned and the app id kept", M.get_play()["player"] == "JoeyCool" and M.get_play()["ms_client_id"] == "my-app-id", M.get_play())
ps.mem_var.set("10"); ps.save()
check("a silly memory value is put in range", mc.MCProfile(mgr.root).memory_mb == 512 and ps.mem_var.get() == "512")
ps.app_var.set(""); ps.sign_in(); pump(.1)
check("signing in without an app id says so", "app id" in ps.msg.cget("text"))
ps.app_var.set("my-app-id")
class FakeLogin:
    def __init__(self, cid, open_url=None, store=None): self.cid, self.store = cid, store
    def run(self, timeout=300):
        self.store.save({"refresh_token": "R", "name": "Realname", "uuid": "u" * 32, "token": "TOK", "expires": time.time() + 7200})
        return {"name": "Realname", "uuid": "u" * 32, "token": "TOK", "type": "msa", "online": True}
real_login = ml.MSLogin; ml.MSLogin = FakeLogin
ps.sign_in(); pump(1, lambda: "Signed in as Realname" in ps.msg.cget("text"))
check("Sign in with Microsoft works and the window shows who", "Signed in as Realname" in ps.acc_label.cget("text") and str(ps.out_btn.cget("state")) == "normal", ps.acc_label.cget("text"))
ml.MSLogin = real_login
# ---------------- starting the game
calls = {}
def fake_prepare(base, loader, mcv, lv, say=None, stop=None, bar=None):
    calls["prepare"] = (Path(base), loader, mcv, lv)
    say("Downloading game libraries (1/2)..."); bar(50)
    return {"version": {"id": "x", "_parent": mcv}, "java": tmp / "rt" / "bin" / "java", "classpath": [], "assets_root": tmp, "game_assets": tmp, "log_arg": "", "loader_version": lv or "47.10.0"}
(tmp / "rt" / "bin").mkdir(parents=True, exist_ok=True); (tmp / "rt" / "bin" / "java").write_text("x")
def fake_build(base, version, java, instance, account, classpath, assets_root, game_assets, memory_mb=0, extra_java="", log_arg="", e=None):
    calls["build"] = (account, Path(instance), memory_mb, extra_java)
    return [str(java), "-fake"]
class P: pid = 77
def fake_start(cmd, instance, popen=None):
    calls["start"] = (cmd, Path(instance)); return P()
ml.prepare, ml.build_command, ml.start_process = fake_prepare, fake_build, fake_start
PIDS = [[]]
me.game_pids = lambda folder: list(PIDS[0])
ps.destroy(); pump(.1)
M.launch(); pump(.1)
check("Start game gets going (the button is off while preparing)", M.preparing or "start" in calls or "Started" in M.status.cget("text") or "ready" in M.status.cget("text").lower(), M.status.cget("text"))
pump(2, lambda: "start" in calls)
check("it prepared for this profile's loader, in the shared game folder", calls["prepare"][1:] == ("forge", "1.20.1", "47.10.0") and calls["prepare"][0] == mm.CACHE / "minecraft_game", calls["prepare"])
acc, inst, mem, extra = calls["build"]
check("a signed-in account is used, with the profile's memory and arguments", acc["name"] == "Realname" and acc["online"] and mem == 512 and extra == "-Dfoo=1", calls["build"])
check("the game starts in the PROFILE folder (worlds, config, saves stay there)", calls["start"][1] == mgr.root and inst == mgr.root, calls["start"])
check("the tab is waiting for the game and offers Cancel", M.run_state == "waiting" and "Started Minecraft (Realname, signed in)" in M.status.cget("text") and M.cancel_btn.winfo_manager() == "pack", (M.run_state, M.status.cget("text")))
PIDS[0] = [123]; pump(2, lambda: M.run_state == "running")
check("when the game shows up it is running, with a Kill game button", M.run_state == "running" and M.kill_btn.winfo_manager() == "pack" and "running" in M.status.cget("text"))
check("the watched folder is the Java the game runs from", M.run_dir == str((tmp / "rt").resolve()), M.run_dir)
PIDS[0] = []; pump(2, lambda: M.run_state == "idle")
check("when it closes straight away the log is pointed to", M.run_state == "idle" and "toolbox_launch.log" in M.status.cget("text"), M.status.cget("text"))
check("Start game is available again", str(M.start_btn.cget("state")) == "normal")
# offline when nobody is signed in
M.account_store().clear()
M.set_play(player="Joey")
calls.clear(); M.launch(); pump(2, lambda: "start" in calls)
check("without an account the player name is used offline", calls["build"][0]["name"] == "Joey" and calls["build"][0]["online"] is False and calls["build"][0]["token"] == "0", calls.get("build"))
PIDS[0] = []; M.run_state = "idle"; M.show_run_buttons(); pump(.2)
# a failure is shown, not thrown
def failing(base, loader, mcv, lv, say=None, stop=None, bar=None): raise me.ModError("Java 17 could not be downloaded.")
ml.prepare = failing
M.run_state = "idle"; M.launch(); pump(1.5, lambda: not M.preparing)
check("a problem is said in words and Start game is back", "Java 17 could not be downloaded." in M.status.cget("text") and str(M.start_btn.cget("state")) == "normal" and M.run_state == "idle", M.status.cget("text"))
# the old version is stored when none was
ml.prepare = fake_prepare
mc.set_profile_values(mgr.root, loader_version=None); M.manager = None
M.run_state = "idle"; M.launch(); pump(2, lambda: calls.get("start") and mc.MCProfile(mgr.root).loader_version == "47.10.0")
check("a profile without a loader version keeps the one that was used", mc.MCProfile(mgr.root).loader_version == "47.10.0")
PIDS[0] = []; M.run_state = "idle"; M.show_run_buttons()
check("the Profiles window offers 'start the game' for Minecraft", M.can_start_game() is True)

# ---------------- picking several mods
mods = mgr.mods_dir
for n in ("a.jar", "b.jar", "c.jar", "d.jar"):
    (mods / n).write_bytes(b"PK\x05\x06" + b"\0" * 18)
M.manager = None; M.refresh_installed(); pump(.3)
rows = list(M.inst.get_children())
check("four mods listed", len(rows) == 4, rows)
check("the list takes several picks", str(M.inst.cget("selectmode")) == "extended")
M.inst.update(); x = 60
def click(row, ctrl=False, shift=False):
    bx = M.inst.bbox(row)
    state = (0x4 if ctrl else 0) | (0x1 if shift else 0)
    M.inst.event_generate("<ButtonPress-1>", x=bx[0] + 30, y=bx[1] + 5, state=state)
    M.inst.event_generate("<ButtonRelease-1>", x=bx[0] + 30, y=bx[1] + 5, state=state)
    pump(.1)
click(rows[0]); click(rows[2], ctrl=True)
check("Ctrl+click adds a mod to the picked ones", set(M.inst.selection()) == {rows[0], rows[2]}, M.inst.selection())
click(rows[3], ctrl=True)
check("Ctrl+click again adds another", set(M.inst.selection()) == {rows[0], rows[2], rows[3]})
click(rows[2], ctrl=True)
check("Ctrl+click on a picked one takes it out", set(M.inst.selection()) == {rows[0], rows[3]})
click(rows[0]); click(rows[3], shift=True)
check("Shift+click picks a stretch", set(M.inst.selection()) == set(rows), M.inst.selection())
M.inst.focus_set(); M.inst.selection_set(rows[0]); M.inst_select_all(); pump(.1)
check("Ctrl+A picks everything", set(M.inst.selection()) == set(rows))
M.inst.selection_set([rows[0], rows[1], rows[2]]); pump(.2)
check("the buttons show how many", M.toggle_btn.cget("text") == "Switch off (3)" and M.remove_btn.cget("text") == "Remove (3)" and "3 mods picked" in M.status.cget("text"), (M.toggle_btn.cget("text"), M.remove_btn.cget("text")))
check("one-mod buttons are off while several are picked", str(M.config_btn.cget("state")) == "disabled" and str(M.back_btn.cget("state")) == "disabled" and M.selected_mod() is None)
M.toggle(); pump(.3)
check("Switch off works on all picked mods at once", all((mods / f"{n}.jar.disabled").exists() for n in "abc") and (mods / "d.jar").exists(), sorted(p.name for p in mods.iterdir()))
check("the same mods stay picked afterwards", len(M.inst.selection()) == 3 and M.toggle_btn.cget("text") == "Switch on (3)", (M.inst.selection(), M.toggle_btn.cget("text")))
check("it says how many were done", "3 mods switched off" in M.status.cget("text"), M.status.cget("text"))
M.toggle(); pump(.3)
check("and on again", all((mods / f"{n}.jar").exists() for n in "abc") and "3 mods switched on" in M.status.cget("text"))
# updates: only the ones that have one
ids = [m["id"] for m in M.inst_ids]
M.updates = {ids[0]: {"state": "update", "latest": "2.0"}, ids[1]: {"state": "ok"}, ids[2]: {"state": "update", "latest": "3.0"}}
M.refresh_installed(); M.inst.selection_set([M.inst.get_children()[i] for i in (0, 1, 2)]); pump(.2)
check("Update shows how many of the picked ones have an update", M.update_btn.cget("text") == "Update (2)" and str(M.update_btn.cget("state")) == "normal", M.update_btn.cget("text"))
got = []
M.begin_update = lambda mods_: got.append([m["id"] for m in mods_])
M.update_selected()
check("Update runs on all picked mods (the ones without an update are skipped there)", got and set(got[0]) == set(ids[:3]), got)
# remove
ANSWER[0] = False; asked.clear()
M.remove(); pump(.1)
check("Remove asks once for all of them, naming them", len(asked) == 1 and asked[0][0] == "Remove mods" and "these 3 mods" in asked[0][1], asked)
check("saying no removes nothing", all((mods / f"{n}.jar").exists() for n in "abc"))
ANSWER[0] = True; asked.clear()
M.inst.selection_set([M.inst.get_children()[i] for i in (0, 1, 2)]); M.remove(); pump(.3)
check("saying yes removes them all, and the one that was not picked stays", not any((mods / f"{n}.jar").exists() for n in "abc") and (mods / "d.jar").exists() and "3 mods removed" in M.status.cget("text"), (sorted(p.name for p in mods.iterdir()), M.status.cget("text")))
check("one mod picked works as before", (lambda: (M.inst.selection_set(M.inst.get_children()[0]), M.inst_pick(), M.remove_btn.cget("text") == "Remove" and M.selected_mod()["name"] != "")[-1])())
print("FAILS", fails) if fails else print("ALL OK")
