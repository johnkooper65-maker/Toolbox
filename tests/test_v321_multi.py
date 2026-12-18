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
class FakeLL:
    def __init__(s): s.ok = True; s.dl = []
    def logged_in(s): return s.ok
    def member_name(s): return "Joey"
    def files(s, url): return [{"name": n, "url": "http://x/" + str(i)} for i, n in enumerate(FILES)]
    def download(s, url, dest, progress=None, **k):
        n = FILES[int(url.rsplit("/", 1)[1])]; s.dl.append(n); Path(dest).mkdir(parents=True, exist_ok=True)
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
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)  # SECRET_MM_BEFORE
app = launcher.Launcher(root); pump(.5)
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)
app.open_by_id("Mod manager"); pump(.6)
tool = app._opened_tool
D, R, C = tool.tab_objs[:3]
prof = tmp / "r2" / "Balatro" / "profiles" / "Default"; prof.mkdir(parents=True)
bal = {"id": "balatro", "name": "Balatro", "steam_ids": ["2379780"], "folder": "Balatro", "steam_folder": "Balatro", "loader": "lovely", "steam_path": tmp, "on_pc": True}
R.games = [bal]; R.shown_games = [bal]; R.game_box.configure(values=["● Balatro"]); R.game_box.current(0)
R.profile_box.configure(values=["Default"]); R.profile_box.set("Default")
R.game_folder = lambda: prof.parent.parent
R.community = lambda: bal
detail = {"id": "555", "name": "Animated Hentai", "author": "x", "version": "1.2", "downloads": 3, "text": "d", "url": "https://www.loverslab.com/files/file/555-ah/",
          "files": [{"name": n, "url": "http://x/" + str(i), "size": 0} for i, n in enumerate(FILES)], "source": "loverslab"}
R.detail = detail; R.show_files(detail)
check("several files: the tick list is shown, the drop-down is not", R.multi and R.files_frame.winfo_manager() == "pack" and R.file_box.winfo_manager() != "pack")
check("... it lists all 6 files, all ticked", R.file_list.size() == 6 and len(R.file_list.curselection()) == 6)
check("... a hint says which files go with the install", "6 files" in R.files_hint.cget("text") and "Tick" in R.files_hint.cget("text"), R.files_hint.cget("text"))
check("... the choice is a list of file numbers", R.chosen_files() == [0, 1, 2, 3, 4, 5])
R.install_btn.configure(state="normal")
# nothing ticked
R.file_list.selection_clear(0, "end"); R.install(); pump(.2)
check("nothing ticked: asked to tick a file, nothing started", "Tick at least one" in R.status.cget("text") and not R.busy and not fake.dl, R.status.cget("text"))
# tick all but "Animated Hentai for Balatro.zip"? -> the parts only have no main.lua; tick the main one and the resources
R.file_list.selection_set(0, "end"); R.install()
check("all ticked: all six downloaded and installed as ONE mod", pump(8, lambda: not R.busy and (prof / "mods").is_dir() and any((prof / "mods").iterdir())), (R.status.cget("text"), fake.dl))
got = sorted(str(f.relative_to(prof / "mods")).replace("\\", "/") for f in (prof / "mods").rglob("*") if f.is_file())
check("... every part is in the same mod folder", got == sorted("AnimatedHentai/" + k.split("/", 1)[1] for c in CONTENT.values() for k in c), got)
check("... one entry in the installed list, with the files it came from", len([m for m in R.manager.installed() if m["id"] == "555"]) == 1
      and R.manager.store.get("555").get("files_chosen") == FILES, R.manager.store.get("555"))
check("... status says it was installed", "was installed" in R.status.cget("text"), R.status.cget("text"))
# update: the same files are picked again from the (changed) list
names = [f["name"] for f in fake.files("")]
check("update picks the same files again", mm.ModTab.update_choice(R.manager.store.get("555"), names) == [0, 1, 2, 3, 4, 5])
check("update: a file that is gone from the page is skipped", mm.ModTab.update_choice({"files_chosen": FILES, "file": FILES[0]}, FILES[:3] + ["new.zip"]) == [0, 1, 2])
check("update of a single-file mod", mm.ModTab.update_choice({"file": "b"}, ["a", "b"]) == 1 and mm.ModTab.update_choice({"file": "zz"}, ["a", "b"]) == 0)
# remove then install only two files
R.manager.remove("555"); fake.dl.clear()
R.show_files(detail); R.file_list.selection_clear(0, "end"); R.file_list.selection_set(2); R.file_list.selection_set(5)
check("two ticked", R.chosen_files() == [2, 5])
R.install()
check("only the ticked files are downloaded", pump(8, lambda: not R.busy and fake.dl) and sorted(fake.dl) == sorted([FILES[2], FILES[5]]), fake.dl)
check("... and installed together", (prof / "mods" / "AnimatedHentai" / "main.lua").is_file() and (prof / "mods" / "AnimatedHentai" / "assets" / "res.png").is_file()
      and not (prof / "mods" / "AnimatedHentai" / "Jokers").exists())
# each as its own mod
R.manager.remove("555"); fake.dl.clear()
R.show_files(detail); R.file_list.selection_clear(0, "end"); R.file_list.selection_set(0); R.file_list.selection_set(5); R.separate_var.set(True)
R.install()
check("'own mod' option: two separate entries", pump(8, lambda: not R.busy and len(fake.dl) == 2) and pump(1, lambda: len([m for m in R.manager.installed() if str(m["id"]).startswith("555-")]) == 2),
      (fake.dl, [m["id"] for m in R.manager.installed()], R.status.cget("text")))
check("... named after their files", sorted(m["name"] for m in R.manager.installed() if str(m["id"]).startswith("555-")) == ["Animated Hentai - Animated Hentai for Balatro", "Animated Hentai - Jokers 1"],
      [m["name"] for m in R.manager.installed()])
# a single-file mod goes back to the drop-down
one = dict(detail, files=[{"name": "only.zip", "url": "http://x/0", "size": 10}])
R.show_files(one)
check("one file: the drop-down is back, the list is hidden", not R.multi and R.file_box.winfo_manager() == "pack" and R.files_frame.winfo_manager() != "pack" and R.chosen_files() == 0)
# a Thunderstore mod keeps its own drop-down
R.show_files({"source": "", "version": "1.0", "files": []})
check("Thunderstore mod: 'latest version' drop-down", not R.multi and "latest version 1.0" in list(R.file_box.cget("values"))[0])
# Deadlock tab: GameBanana-style two files merged
dl = tmp / "Deadlock"; (dl / "game" / "citadel").mkdir(parents=True); (dl / "game" / "citadel" / "gameinfo.gi").write_text("{\n\tGame\tcitadel\n\tGame\tcore\n}\n")
D.set_path(dl); pump(.2)
def fdl(url, dest, progress=None):
    Path(dest).parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest, "w") as z: z.writestr("pak0%s_dir.vpk" % url[-1], "V")
    if progress: progress(1, 1)
me.download = fdl
gb = {"id": 9, "name": "GB mod", "version": "1", "url": "u", "files": [{"name": "a.zip", "url": "http://x/1", "size": 5}, {"name": "b.zip", "url": "http://x/2", "size": 5}]}
D.detail = gb; D.show_files(gb); D.install_btn.configure(state="normal")
check("GameBanana mod with 2 files: the list is used", D.multi and D.file_list.size() == 2)
D.install()
pump(8, lambda: not D.busy)
vpks = sorted(f.name for f in (dl / "game" / "citadel" / "addons").glob("*.vpk*")) if (dl / "game" / "citadel" / "addons").is_dir() else []
check("... both files are installed", len(vpks) == 2 and "was installed" in D.status.cget("text"), (vpks, D.status.cget("text")))
print("FAILS:", fails or "none")
