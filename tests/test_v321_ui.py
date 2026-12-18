import json, os, sys, tempfile, time, zipfile
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import simpledialog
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
def fake_fetch(url, timeout=30):
    if "Mod/Index" in url or "Util/Search" in url:
        return json.dumps({"_aMetadata": {"_nRecordCount": 0}, "_aRecords": []}).encode()
    if "experimental/community" in url:
        return json.dumps({"results": [{"identifier": "riskofrain2", "name": "Risk of Rain 2"}], "pagination": {"next_link": None}}).encode()
    if "cyberstorm/listing" in url:
        return json.dumps({"count": 0, "results": []}).encode()
    raise me.ModError("no " + url)
me.fetch = fake_fetch; me.steam_roots = lambda: []; me.r2_data_dir = lambda: None
class FakeLL:
    ok = True; dl = []
    def logged_in(s): return True
    def member_name(s): return "Joey"
    def files(s, url): return [{"name": "Hentai v1", "url": "http://x/dl1"}]
    def download(s, url, dest, progress=None, **k):
        s.dl.append(url); Path(dest).mkdir(parents=True, exist_ok=True); f = Path(dest) / "AnimatedHentai.zip"
        with zipfile.ZipFile(f, "w") as z:
            z.writestr("AnimatedHentai/main.lua", "m"); z.writestr("AnimatedHentai/AnimatedHentai.json", "{}")
        return f
mm._LL = FakeLL()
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
# -------- every tab has the import buttons
for n, t in (("Deadlock", D), ("r2modman", R), ("CrossWorlds", C)):
    check(f"{n}: Import buttons on the Installed page", t.import_files_btn.winfo_exists() and t.import_folder_btn.winfo_exists() and t.import_files_btn.cget("text") == "Files or archives...")
# -------- Deadlock: import a loose .vpk
dl = tmp / "Deadlock"; (dl / "game/citadel").mkdir(parents=True)
(dl / "game/citadel/gameinfo.gi").write_text("{\n\tGame\tcitadel\n\tGame\tcore\n}\n")
D.set_path(dl); pump(.2); D.nb.select(D.inst_page) if hasattr(D, "inst_page") else None
vpk = tmp / "my skin.vpk"; vpk.write_bytes(b"VPK")
asked = []
simpledialog.askstring = lambda title, prompt, **kw: (asked.append(kw.get("initialvalue")), "My Skin")[1]
mm.filedialog.askopenfilenames = lambda **kw: (str(vpk),)
D.import_mod_files()
check("the name is asked with the file name as the default", asked == ["my skin"], asked)
check("Deadlock: the file is imported and installed", pump(5, lambda: not D.busy and (dl / "game/citadel/addons/pak01_dir.vpk").exists()), D.status.cget("text"))
check("status says imported", "My Skin was imported" in D.status.cget("text"), D.status.cget("text"))
check("it appears in the Installed list", len(D.inst_ids) == 1 and D.inst_ids[0]["name"] == "My Skin")
# cancel the name -> nothing happens
simpledialog.askstring = lambda *a, **k: None
D.import_mod_files(); pump(.4)
check("cancelling the name imports nothing", len(D.inst_ids) == 1 and not D.busy)
# not set up -> the usual message
C.set_path(""); C.import_mod_folder  # exists
mm.filedialog.askdirectory = lambda **kw: str(tmp)
C.path_var.set(""); C.manager = None
C.import_mod_folder(); pump(.3)
check("CrossWorlds without a folder says where to set it", "tell the manager" in C.status.cget("text").lower(), C.status.cget("text"))
# CrossWorlds: folder import
cw = tmp / "CW"; (cw / "UNION/Content/Paks").mkdir(parents=True); (cw / "UNION/Content/Paks/pakchunk0.pak").write_text("g")
C.set_path(cw); pump(.2)
modf = tmp / "Shadow mod"; modf.mkdir(); (modf / "Sh_P.pak").write_text("p"); (modf / "Sh_P.utoc").write_text("u"); (modf / "Sh_P.ucas").write_text("c")
mm.filedialog.askdirectory = lambda **kw: str(modf)
simpledialog.askstring = lambda *a, **k: "Shadow"
C.import_mod_folder()
check("CrossWorlds: a folder is imported", pump(5, lambda: not C.busy and (cw / "UNION/Content/Paks/~mods/Sh_P.pak").exists()) and len(C.inst_ids) == 1, C.status.cget("text"))
# error from the engine is shown, not raised
bad = tmp / "nothing.txt"; bad.write_text("x")
mm.filedialog.askopenfilenames = lambda **kw: (str(bad),)
C.import_mod_files()
check("a file that holds no mod shows the reason", pump(4, lambda: not C.busy and ".pak" in C.status.cget("text")), C.status.cget("text"))
# busy blocks
D.busy = True; asked.clear(); D.import_mod_files(); D.busy = False
# -------- r2 tab with a Lovely game
tool.tabs.select(R); root.update(); R.shown(); pump(1)
bal = {"id": "balatro", "name": "Balatro", "loader": "lovely", "on_pc": False, "steam_ids": [], "steam_path": "", "folder": ""}
R.community = lambda: bal
R.game_changed(keep_page=True)
mm.filedialog.askopenfilenames = lambda **kw: ()
zp = tmp / "Cool Joker Pack.zip"
with zipfile.ZipFile(zp, "w") as z: z.writestr("CoolJokers/main.lua", "m"); z.writestr("CoolJokers/CoolJokers.json", "{}")
mm.filedialog.askopenfilenames = lambda **kw: (str(zp),)
simpledialog.askstring = lambda *a, **k: "Cool Jokers"
R.import_mod_files()
prof = mm.CACHE / "profiles" / "Balatro" / "profiles" / "Default"
check("r2 tab: a profile is made when you import and the mod is unpacked in mods/", pump(5, lambda: not R.busy and (prof / "mods/CoolJokers/main.lua").exists()), (R.status.cget("text"), list(prof.rglob("*")) if prof.exists() else "no profile"))
check("it appears as on in the list", any(m["name"] == "Cool Jokers" and m["enabled"] for m in R.inst_ids), R.inst_ids)
# LoversLab download on the r2 tab -> installed into the profile
R.items = R.all_items = [{"id": "ll9", "name": "Animated Hentai for Balatro", "author": "x", "url": "https://www.loverslab.com/files/file/9-a/", "source": "loverslab", "likes": 1, "category": ""}]
R.apply_filters(rebuild_categories=True); R.select_item(0); pump(3, lambda: len(R.detail.get("files") or []) == 1)
R.install()
check("r2 tab: a LoversLab download is unpacked and installed in the profile", pump(6, lambda: not R.busy and (prof / "mods/AnimatedHentai/main.lua").exists()), R.status.cget("text"))
check("the message says where", "installed in the Default profile" in R.status.cget("text") and "unpack it into the game yourself" not in R.status.cget("text"), R.status.cget("text"))
check("both mods are listed", sorted(m["name"] for m in R.inst_ids) == ["Animated Hentai for Balatro", "Cool Jokers"], [m["name"] for m in R.inst_ids])
# switch off / remove from the UI
R.inst.selection_set("0" if R.inst_ids[0]["name"] == "Animated Hentai for Balatro" else "1"); R.inst_pick()
R.toggle(); pump(.3)
check("switch off from the list (lovely)", (prof / "mods/AnimatedHentai/.lovelyignore").exists() and "off" in [R.inst.item(i)["values"][-1] for i in R.inst.get_children()])
mm.messagebox.askyesno = lambda *a, **k: True
R.inst.selection_set("0" if R.inst_ids[0]["name"] == "Animated Hentai for Balatro" else "1"); R.inst_pick()
R.remove(); pump(.3)
check("remove from the list", not (prof / "mods/AnimatedHentai").exists() and len(R.inst_ids) == 1)
# a game with another loader works too
bal2 = dict(bal, loader="northstar", name="Titanfall", id="titanfall2")
R.community = lambda: bal2
R.game_changed(keep_page=True)
nsz = tmp / "ns.zip"
with zipfile.ZipFile(nsz, "w") as z: z.writestr("mods/Author.Mod/mod.json", "j")
mm.filedialog.askopenfilenames = lambda **kw: (str(nsz),)
simpledialog.askstring = lambda *a, **k: "NS"
R.import_mod_files()
check("another loader (Northstar): imported too", pump(5, lambda: not R.busy and (mm.CACHE / "profiles/Titanfall/profiles/Default/R2Northstar/mods/Author.Mod/mod.json").exists()), R.status.cget("text"))
# starting the game with a lovely profile is explained
R.community = lambda: dict(bal, steam_ids=[1], steam_path=str(tmp), loader="melonloader")
sys_plat = sys.platform; mm.sys.platform = "win32"
R.launch_modded(); mm.sys.platform = sys_plat
check("start-with-profile says which games it is for", "BepInEx and Lovely" in R.status.cget("text"), R.status.cget("text"))
# a BepInEx game (loader empty) via the tab
R.community = lambda: {"id": "riskofrain2", "name": "Risk of Rain 2", "loader": "bepinex", "on_pc": False, "steam_ids": [], "steam_path": "", "folder": ""}
R.game_changed(keep_page=True)
dllf = tmp / "Cool.dll"; dllf.write_text("d")
mm.filedialog.askopenfilenames = lambda **kw: (str(dllf),)
simpledialog.askstring = lambda *a, **k: "Cool plugin"
R.import_mod_files()
p2 = mm.CACHE / "profiles" / "RiskofRain2" / "profiles" / "Default"
check("BepInEx game: a loose dll lands in BepInEx/plugins", pump(5, lambda: not R.busy and (p2 / "BepInEx/plugins/Cool plugin/Cool.dll").exists()), R.status.cget("text"))

# -------- found mods are listed by the Deadlock / CrossWorlds tabs
dl3 = tmp / "Deadlock3"; (dl3 / "game/citadel/addons").mkdir(parents=True)
(dl3 / "game/citadel/gameinfo.gi").write_text("{\n\tGame\tcitadel\n\tGame\tcore\n}\n")
(dl3 / "game/citadel/addons/pak01_dir.vpk").write_text("x"); (dl3 / "game/citadel/addons/pak02_dir.vpk.disabled").write_text("x")
D.set_path(dl3); pump(.3)
check("Deadlock tab: an existing mod is found and listed (pak01 is already known from the earlier import)", [m["id"] for m in D.inst_ids if m["id"].startswith("found-")] == ["found-pak02_dir.vpk"] and "Found 1 mod already installed" in D.status.cget("text"), (D.inst_ids, D.status.cget("text")))
idx = [m["id"] for m in D.inst_ids].index("found-pak02_dir.vpk")
D.inst.selection_set(str(idx)); D.inst_pick(); D.toggle(); pump(.2)
check("a found mod can be switched on from the list", (dl3 / "game/citadel/addons/pak02_dir.vpk").exists())
cw3 = tmp / "CW3"; (cw3 / "UNION/Content/Paks/~mods").mkdir(parents=True); (cw3 / "UNION/Content/Paks/pakchunk0.pak").write_text("g")
(cw3 / "UNION/Content/Paks/~mods/Old_P.pak").write_text("x")
C.set_path(cw3); pump(.3)
check("CrossWorlds tab: an existing mod is found and listed", [m["id"] for m in C.inst_ids if m["id"].startswith("found-")] == ["found-Old_P"] and "Found 1 mod already" in C.status.cget("text"), (C.inst_ids, C.status.cget("text")))
if os.environ.get("SHOT"):
    import subprocess; tool.tabs.select(D); R.nb.select(R.inst_page) if hasattr(R, "inst_page") else None; pump(.6)
    subprocess.run(["import", "-window", "root", "/tmp/import_ui.png"])
print("\nFAILS:", fails if fails else "none")
root.destroy()
sys.exit(1 if fails else 0)
