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
from toolbox_app import jobs
def tracked(): return [j for j in jobs.QUEUE.jobs if j.tracked and j.title == "Installing mods" and j.status == "active"]
check("no queue job before anything is installed", not tracked())
pick(A); R.install(); pump(.3)
t = tracked()
check("the queue shows in the Jobs window while installing", len(t) == 1 and t[0].tool == "Mod manager", [(j.tool, j.title, j.status) for j in jobs.QUEUE.jobs])
check("... with what is installing", "Installing Mod A" in t[0].message, t[0].message)
pick(B); R.install(); pick(Cm); R.install(); pump(.2)
t = tracked()
check("still one entry for three mods, with the waiting count", len(t) == 1 and "2 waiting" in t[0].message, [j.message for j in t])
check("the entry takes no parallel place", all(j.tracked for j in t) and not [j for j in jobs.QUEUE.jobs if j.status == "active" and not j.tracked])
GATE[FILES[0]].set(); pump(5, lambda: R.q_current and R.q_current["name"] == "Mod B")
t = tracked()
check("progress follows (1 of 3 done)", len(t) == 1 and 30 < (t[0].progress or 0) < 70 and "Installing Mod B" in t[0].message, (t and t[0].progress, t and t[0].message))
# cancel from the Jobs window: waiting mods are dropped, the running one finishes
ok = jobs.QUEUE.cancel_job(t[0]); pump(.3)
check("cancelling in the Jobs window drops the waiting mod", [j["name"] for j in R.q_jobs] == [] and R.q_current["name"] == "Mod B", (R.q_jobs, R.q_current))
check("the entry is closed at once (the Jobs window does that) and not opened again for Mod B", t[0].status == "cancelled" and not tracked(), (t[0].status, tracked()))
GATE[FILES[1]].set(); pump(6, lambda: not R.q_active)
pump(.3)
check("Mod B finished anyway; the entry is still the cancelled one", t[0].status == "cancelled" and not tracked(), (t[0].status, t[0].message))
check("Mod A and Mod B were installed, C was not", sorted(m["name"] for m in R.current_manager().installed()) == ["Mod A", "Mod B"], [m["name"] for m in R.current_manager().installed()])
# a second run starts a new entry and finishes as done
pick(Cm); R.install(); pump(.3)
t2 = tracked()
check("a new run, a new entry", len(t2) == 1 and t2[0] is not t[0])
GATE[FILES[2]].set()
pump(6, lambda: not R.q_active); pump(.3)
check("finished normally: done", t2[0].status == "done", (t2[0].status, t2[0].message))
# a failing install ends the entry as failed
FAIL.add(FILES[0])
pick(A); R.install(); pump(6, lambda: not R.q_active); pump(.3)
fl = [j for j in jobs.QUEUE.jobs if j.tracked and j.title == "Installing mods"][-1]
check("a failed install: the entry says failed", fl.status == "failed" and "no" in fl.message, (fl.status, fl.message))
log = me.mm_log_path().read_text(encoding="utf-8")
check("the log has starts, successes and the failure with a time", "install started: Mod A" in log and "install done: Mod C in" in log and "install FAILED: Mod A after" in log, log[-500:])
print("FAILS:", fails or "none")
root.destroy()
