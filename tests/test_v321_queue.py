import json, os, sys, tempfile, time, zipfile, shutil
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app import core, launcher, killswitch as ks, modmgr_engine as me, ll_engine, theme, system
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
me.steam_roots = lambda: []
me.r2_data_dir = lambda: None
FILES = ["Jokers 1.rar", "Jokers 2.rar", "Resources.zip", "Spectrals.rar", "Tarots.rar", "Animated Hentai for Balatro.zip"]
CONTENT = {   # what each download holds (made-up layout: parts of ONE mod folder)
    "Jokers 1.rar": {"AnimatedHentai/Jokers/j1.png": "1"}, "Jokers 2.rar": {"AnimatedHentai/Jokers/j2.png": "2"},
    "Resources.zip": {"AnimatedHentai/assets/res.png": "r"}, "Spectrals.rar": {"AnimatedHentai/Spectrals/s.png": "s"},
    "Tarots.rar": {"AnimatedHentai/Tarots/t.png": "t"},
    "Animated Hentai for Balatro.zip": {"AnimatedHentai/main.lua": "print()", "AnimatedHentai/AnimatedHentai.json": "{}"}}
import threading
GATE = {}                                                  # name -> Event: a download waits for it
FAIL = set()
class FakeLL:
    def __init__(s): s.ok = True; s.dl = []
    def logged_in(s): return s.ok
    def member_name(s): return "Joey"
    def files(s, url): return [{"name": n, "url": "http://x/" + str(i)} for i, n in enumerate(FILES)]
    def download(s, url, dest, progress=None, **k):
        n = FILES[int(url.rsplit("/", 1)[1])]; s.dl.append(n); Path(dest).mkdir(parents=True, exist_ok=True)
        ev = GATE.get(n)
        if ev: ev.wait(10)
        if n in FAIL: raise me.ModError("LoversLab said no for " + n)
        f = Path(dest) / (Path(n).stem + ".zip")                 # (the content is a zip whatever the name says: the engine goes by what is inside)
        with zipfile.ZipFile(f, "w") as z:
            for k, v in CONTENT[n].items(): z.writestr(k, v)
        if progress: progress(1, 1)
        return f
fake = FakeLL(); mm._LL = fake
root = tk.Tk(); root.geometry("1250x900+0+0")
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
mm.R2ModmanTab.load_games = staticmethod(lambda: [])           # (the tab's own "look for games" job is not under test, and it would land at a random moment)
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)  # SECRET_MM_BEFORE
app = launcher.Launcher(root); pump(.5)
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)
app.open_by_id("Mod manager"); pump(.6)
tool = app._opened_tool
D, R, C = tool.tab_objs[:3]
pump(2, lambda: R.games_loaded and not R._busy); pump(.3)  # let that (empty) job finish before the test sets up its own game
prof = tmp / "r2" / "Balatro" / "profiles" / "Default"; prof.mkdir(parents=True)
bal = {"id": "balatro", "name": "Balatro", "steam_ids": ["2379780"], "folder": "Balatro", "steam_folder": "Balatro", "loader": "lovely", "steam_path": tmp, "on_pc": True}
R.games = [bal]; R.shown_games = [bal]; R.game_box.configure(values=["● Balatro"]); R.game_box.current(0)
R.profile_box.configure(values=["Default"]); R.profile_box.set("Default")
R.game_folder = lambda: prof.parent.parent
R.community = lambda: bal

def mod(i, name, files=(5,)):
    return {"id": str(700 + i), "name": name, "author": "x", "version": "1", "downloads": 1, "text": "d", "url": "https://www.loverslab.com/files/file/%d-x/" % (700 + i),
            "files": [{"name": FILES[f], "url": "http://x/" + str(f), "size": 0} for f in files], "source": "loverslab"}
# one file per mod: the file number is the mod's (so FILES[f] names the gate)
A, B, Cm = mod(1, "Mod A", (0,)), mod(2, "Mod B", (1,)), mod(3, "Mod C", (2,))
CONTENT["Jokers 1.rar"] = {"A/main.lua": "a"}; CONTENT["Jokers 2.rar"] = {"B/main.lua": "b"}; CONTENT["Resources.zip"] = {"C/main.lua": "c"}
for n in FILES[:3]: GATE[n] = threading.Event()
def pick(d):
    R.detail = d; R.show_files(d); R.install_btn.configure(state="normal")
pick(A); R.install(); pump(.3)
check("1st mod: installing", R.q_active and R.q_current["name"] == "Mod A" and R.busy and not R._busy, (R.q_active, R.status.cget("text")))
check("the queue row shows what is installing", R.queue_row.winfo_manager() == "pack" and "Installing: Mod A" in R.queue_label.cget("text"), R.queue_label.cget("text"))
check("the Install button stays usable while a mod installs", str(R.install_btn.cget("state")) == "normal")
check("browsing is not blocked by the queue", str(R.search_btn.cget("state")) == "normal")
pick(B); R.install(); pick(Cm); R.install(); pump(.2)
check("2 more mods wait", [j["name"] for j in R.q_jobs] == ["Mod B", "Mod C"] and "Waiting (2): Mod B, Mod C" in R.queue_label.cget("text"), R.queue_label.cget("text"))
check("... and the status says one was added", "added to the queue" in R.status.cget("text"), R.status.cget("text"))
pick(B); R.install(); pump(.1)
check("the same mod twice is refused", "already in the queue" in R.status.cget("text") and len(R.q_jobs) == 2, R.status.cget("text"))
pick(A); R.install(); pump(.1)
check("the mod that is installing now is refused too", "already in the queue" in R.status.cget("text") and len(R.q_jobs) == 2)
# other tasks wait for the queue
check("importing / updating is refused while the queue runs", R.refuse_busy() is True and "queue" in R.status.cget("text"), R.status.cget("text"))
R.launch_modded(); pump(.1)
check("starting the game is refused while mods install", R.q_active and ("still being installed" in R.status.cget("text") or "Pick a game" in R.status.cget("text") or "Windows" in R.status.cget("text")), R.status.cget("text"))
R.begin_launch("Balatro", 2379780, [], tmp); pump(.1)
check("begin_launch refuses while mods install (nothing asked of Steam)", "still being installed" in R.status.cget("text") and R.run_state == "idle", R.status.cget("text"))
# messages land in this tab even when another tab is showing
tool.tabs.select(D); root.update()
D.say("D's own status")
FAIL.add(FILES[1])                                          # Mod B will fail
GATE[FILES[0]].set(); pump(3, lambda: R.q_current and R.q_current["name"] == "Mod B")
check("A is installed, B started", (prof / "mods" / "A" / "main.lua").is_file() and R.q_current and R.q_current["name"] == "Mod B", (R.q_current, R.status.cget("text")))
GATE[FILES[1]].set(); pump(3, lambda: R.q_current and R.q_current["name"] == "Mod C")
check("B failed: C still runs", R.q_current and R.q_current["name"] == "Mod C")
GATE[FILES[2]].set(); pump(5, lambda: not R.q_active)
check("the queue is done: C installed, B not", (prof / "mods" / "C" / "main.lua").is_file() and not (prof / "mods" / "B").exists())
t = R.status.cget("text")
check("the summary names the failure", t.startswith("2 of 3 mods were installed") and "Mod B" in t and "said no" in t, t)
check("the queue row is hidden again", R.queue_row.winfo_manager() != "pack" and not R.busy)
check("the other tab's status was not touched", D.status.cget("text") == "D's own status", D.status.cget("text"))
tool.tabs.select(R); root.update()
check("the installed list has A and C", sorted(m["name"] for m in R.manager.installed() if m["id"] in ("701", "703")) == ["Mod A", "Mod C"])
# all fine -> one summary line; clear waiting
for n in FILES[:3]: GATE[n] = threading.Event()
FAIL.clear()
R.manager.remove("701"); R.manager.remove("703")
pick(A); R.install(); pump(.3); pick(B); R.install(); pick(Cm); R.install(); pump(.2)
R.clear_queue(); pump(.1)
check("Clear waiting drops the waiting mods, not the running one", R.q_active and R.q_current["name"] == "Mod A" and not R.q_jobs and "taken off" in R.status.cget("text"), R.status.cget("text"))
GATE[FILES[0]].set(); pump(4, lambda: not R.q_active)
check("a queue of one shows that mod's own message", "Mod A was installed" in R.status.cget("text"), R.status.cget("text"))
for n in FILES[:3]: GATE[n] = threading.Event(); GATE[n].set()
R.manager.remove("701")
pick(A); R.install(); pick(B); R.install(); pick(Cm); R.install()
pump(6, lambda: not R.q_active and not R.q_jobs)
check("three mods: one summary", R.status.cget("text") == "All 3 mods were installed.", R.status.cget("text"))
# a task that is not an install keeps the old rule
R.set_busy(True); pick(A)
R.install(); pump(.1)
check("another task running: told to wait, nothing queued", "Wait for the current task" in R.status.cget("text") and not R.q_jobs)
R.set_busy(False)
print("FAILS:", fails or "none")
