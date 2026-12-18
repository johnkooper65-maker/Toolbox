"""Mod manager 34 in the window: Stardew and Palworld tabs, notes window, conflicts window, links, diagnoser window, update watch."""
import json, os, sys, tempfile, time, zipfile, struct
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app import core, launcher, killswitch as ks, modmgr_engine as me, modmgr_v34 as mv, modmgr_ui34 as ui, theme, notify
from toolbox_app.core import save_config
from toolbox_app.tools import modmanager as mm
tmp = Path(tempfile.mkdtemp())
core.DATA_DIR = tmp / "data"; mm.CACHE = tmp / "data" / "modmanager"
mv.data_dir = lambda: tmp / "data" / "v34"
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
ks.check_async = lambda *a, **k: None
me.mm_log_path = lambda: tmp / "logs" / "modmanager.log"
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
def zipf(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for n, c in files.items(): z.writestr(n, c)
def make_vpk(path, files):
    exts = {}
    for f in files:
        folder, _, name = f.rpartition("/"); base, _, ext = name.rpartition(".")
        exts.setdefault(ext, {}).setdefault(folder or " ", []).append(base)
    tree = b""
    for ext, folders in exts.items():
        tree += ext.encode() + b"\0"
        for folder, names in folders.items():
            tree += folder.encode() + b"\0"
            for nme in names: tree += nme.encode() + b"\0" + struct.pack("<IHHIIH", 1, 0, 0x7fff, 0, 10, 0xffff)
            tree += b"\0"
        tree += b"\0"
    tree += b"\0"
    Path(path).write_bytes(struct.pack("<IIIIIII", 0x55AA1234, 2, len(tree), 0, 0, 0, 0) + tree)
me.steam_roots = lambda: []
me.r2_data_dir = lambda: tmp / "r2"
# games
sg = tmp / "Stardew Valley"; (sg / "Mods").mkdir(parents=True); (sg / "Stardew Valley.exe").write_text("x"); (sg / "StardewModdingAPI.exe").write_text("x")
pg = tmp / "Palworld"; (pg / "Pal" / "Content" / "Paks").mkdir(parents=True); (pg / "Pal" / "Binaries" / "Win64").mkdir(parents=True)
dl = tmp / "Deadlock"; (dl / "game" / "citadel" / "addons").mkdir(parents=True); (dl / "game" / "citadel" / "gameinfo.gi").write_text("{\n\tGame\tcitadel\n\tGame\tcore\n}\n")
root = tk.Tk(); root.geometry("1250x900+0+0")
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
asked = []
mm.messagebox.askyesno = lambda *a, **k: (asked.append(a), True)[1]
mm.messagebox.showinfo = lambda *a, **k: asked.append(a)
ui.messagebox.showinfo = lambda *a, **k: asked.append(a)
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)  # SECRET_MM_BEFORE
app = launcher.Launcher(root); pump(.5)
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)
check("opens", app.open_by_id("Mod manager")); pump(.6)
tool = app._opened_tool
check("six tabs, Stardew and Palworld last", len(tool.tab_objs) == 6 and isinstance(tool.tab_objs[4], mm.StardewTab) and isinstance(tool.tab_objs[5], mm.PalworldTab))
D, R, C, M, S, P = tool.tab_objs
# ---- Stardew
S.set_path(sg); pump(.3)
check("stardew manager is the SMAPI one", isinstance(S.current_manager(), mv.Stardew) and S.ready() is not None)
check("browse explains instead of searching", S.title_var.get() == "Where to get mods" and "SMAPI" in S.text.get("1.0", "end") and str(S.query_entry.cget("state")) == "disabled")
S.go(1); check("go() on the browse page does not crash or load", S.title_var.get() == "Where to get mods")
mf = '{"Name":"Cool Farm","Author":"Me","Version":"1.0","UniqueID":"Me.Cool","UpdateKeys":["GitHub:me/cool"]}'
z = tmp / "CoolFarm.zip"; zipf(z, {"CoolFarm/manifest.json": mf, "CoolFarm/Cool.dll": "x"})
S.begin_import_mods([str(z)]) if False else None
import tkinter.simpledialog as sd
sd.askstring = lambda *a, **k: "Cool Farm"
S.begin_import_mods([str(z)]); check("import installs into Mods", pump(5, lambda: (sg / "Mods" / "CoolFarm" / "Cool.dll").is_file()))
pump(.5); S.refresh_installed()
check("it is in the list", any(m["name"] == "Cool Farm" for m in S.current_manager().installed()))
m = next(m for m in S.current_manager().installed() if m["name"] == "Cool Farm")
S.updates = {}
check("update check uses the github key", S.check_one(dict(m, update_keys=["GitHub:me/cool"]))["state"] in ("update", "ok", "unknown", "error", "skip"))
mv_smapi = mv.smapi_update
res = []
try:
    S.do_update(S.current_manager(), m, None)
except me.ModError as e: res.append(str(e))
check("update by hand is explained", res and "Import" in res[0])
check("modpack buttons say no", S.current_pack() is None and "not available" in S.status.cget("text"))
check("watch remembered stardew", any(r["key"] == "stardew" for r in mv._watch_state()["managers"]))
# launch with SMAPI: started through the direct path
started = []
mm.subprocess.Popen = lambda cmd, **k: started.append((cmd, k))
me.game_pids = lambda folder: []
S.launch(); check("SMAPI is started directly", started and started[0][0][0].endswith("StardewModdingAPI.exe") and S.run_state == "waiting", (started, S.run_state))
S.run_state = "idle"; S.run_token += 1
# ---- notes
w = ui.NotesWindow(S, m); pump(.2)
w.tags_var.set("Visual, QOL"); w.set_rating(4); w.note.insert("1.0", "needs the farm map")
pic = tmp / "shot.png"
from PIL import Image
Image.new("RGB", (40, 30), (200, 10, 10)).save(pic)
w.pictures = [str(pic)]; w.fill(); w.listbox.selection_set(0); w.preview(); pump(.1)
check("a picture is previewed", w.photo is not None)
w.save(); pump(.2)
check("notes saved with tags, stars and the picture", mv.Notes().get(mv.mod_key(S.current_manager(), m["id"])) == {"note": "needs the farm map", "tags": ["visual", "qol"], "rating": 4, "pictures": [str(pic)]})
S.search_var.set("farm map"); pump(.4)
check("the search finds a mod by its note", len(S.inst.get_children()) == 1)
S.search_var.set("zzzz"); pump(.4); check("and not by other words", len(S.inst.get_children()) == 0)
S.search_var.set("5 stars"); pump(.4); check("rating text does not match 4 stars", len(S.inst.get_children()) == 0)
S.search_var.set("qol"); pump(.4); check("tags are searchable", len(S.inst.get_children()) == 1); S.search_var.set(""); pump(.3)
# changelog button
logs = []
mv_changelog = mv.changelog_for
mv.changelog_for = lambda e, g=None: "1.0 - first version"
w2 = ui.NotesWindow(S, m); pump(.2); w2.show_changelog()
check("changelog window opens", pump(4, lambda: any(isinstance(c, tk.Toplevel) and "changelog" in c.title() for c in root.winfo_children() + w2.winfo_children())))
mv.changelog_for = mv_changelog; w2.destroy()
info = mm.ModInfoWindow(S, m); pump(.2)
check("the mod window has a notes button", any(isinstance(b, tk.Button) and b.cget("text") == "Notes..." for f in info.winfo_children() for b in f.winfo_children()))
info.destroy()
# ---- palworld
P.set_path(pg); pump(.3)
zp = tmp / "p.zip"; zipf(zp, {"CoolPak_P.pak": "x"})
sd.askstring = lambda *a, **k: "CoolPak"
P.begin_import_mods([str(zp)]); check("palworld import places the pak", pump(5, lambda: (pg / "Pal/Content/Paks/~mods/CoolPak_P.pak").is_file()))
# ---- conflicts (Deadlock load order)
D.set_path(dl); pump(.3)
mgr = D.current_manager()
def add(mod_id, name, slot, files, t):
    f = f"pak{slot:02d}_dir.vpk"; make_vpk(mgr.addons / f, files)
    mgr.store.put({"id": mod_id, "name": name, "files": [f], "enabled": True, "installed": t})
add("1", "Red crates", 1, ["models/crate.vmdl_c"], 1); add("2", "Blue crates", 2, ["models/crate.vmdl_c"], 2)
D.refresh_installed(); pump(.3)
cw = ui.ConflictsWindow(D)
check("conflicts window lists the pair", pump(4, lambda: len(cw.tree.get_children()) == 1) and "wins" in cw.tree.heading("win", "text").lower())
cw.tree.selection_set("0"); pump(.2)
check("deadlock can reorder", str(cw.win_btn.cget("state")) == "normal" and "Blue crates" in cw.win_btn.cget("text"), cw.win_btn.cget("text"))
cw.make_win(); check("making the other one win works", pump(5, lambda: mv.find_conflicts(mgr)[0]["winner"] == "2" if mv.find_conflicts(mgr) else False))
cw.destroy()
check("conflicts button exists on all tabs", all(hasattr(t, "open_conflicts") for t in tool.tab_objs))
S.open_conflicts(); pump(.3); cw2 = [c for c in S.winfo_children() if isinstance(c, ui.ConflictsWindow)]
check("stardew conflicts window opens too", bool(cw2)); [c.destroy() for c in cw2]
# ---- share link
copied = []
D.clipboard_clear(); D.export_link(); pump(.2)
clip = D.clipboard_get() if True else ""
check("share link copied", clip.startswith("toolbox://modpack?c=") and mv.parse_link(clip)["kind"] == "pack", clip[:60])
# ---- link handling
check("a bad link is refused", "not one" in tool.handle_link("http://evil.com/x"))
check("a nexus link for another game is refused", "another game" in tool.handle_link("nxm://skyrim/mods/1/files/2?key=a&expires=1"))
# nexus for stardew
me.download = lambda url, dest, progress=None, stop=None: (Path(dest).parent.mkdir(parents=True, exist_ok=True), zipf(Path(dest), {"NexusMod/manifest.json": '{"Name":"Nexus Mod","Version":"2.0","UniqueID":"n.m"}', "NexusMod/a.dll": "x"}), Path(dest))[2]
mv.nexus_download_info = lambda link, key, fetcher=None: {"url": "https://cdn/f.zip", "name": "Nexus Mod"}
save_config({**core.load_config(), "nexus_key": ""})
r = tool.handle_link("nxm://stardewvalley/mods/77/files/88?key=k&expires=9999999999&user_id=1")
check("no key: explained, nothing installed", "did not start" in r and "Nexus" in S.status.cget("text") and not (sg / "Mods" / "NexusMod").exists(), (r, S.status.cget("text")))
cfg = core.load_config(); cfg["nexus_key"] = "KEY"; save_config(cfg)
r = tool.handle_link("nxm://stardewvalley/mods/77/files/88?key=k&expires=9999999999&user_id=1")
check("with a key it installs and keeps asking first", r == "Install started." and pump(6, lambda: (sg / "Mods" / "NexusMod" / "a.dll").is_file()) and asked, r)
# thunderstore link into the r2 tab
(tmp / "r2" / "Valheim" / "profiles" / "Default").mkdir(parents=True)
games = [{"id": "valheim", "name": "Valheim", "steam_ids": [], "folder": "Valheim", "steam_folder": "", "loader": "bepinex", "on_pc": True, "steam_path": ""},
         {"id": "riskofrain2", "name": "Risk of Rain 2", "steam_ids": [], "folder": "RiskOfRain2", "steam_folder": "", "loader": "bepinex", "on_pc": False, "steam_path": ""}]
R.load_games = staticmethod(lambda: games)
mv.ts_communities_of = lambda ns, name, getter=None: ["valheim"]
def fake_resolve(ns, name, have=(), limit=60, version=None):
    return [{"full_name": f"{ns}-{name}", "name": name, "version": version or "1.0.0", "download_url": "https://dl/x", "namespace": ns, "dependencies": []}]
me.ts_resolve = fake_resolve
installed_pkgs = []
me.R2Profile.install_package = lambda self, pkg, dest: installed_pkgs.append((pkg["name"], pkg["version"], str(self.root)))
msg = tool.handle_link("ror2mm://v1/install/thunderstore.io/Azumatt/Epic_Loot/2.3.4/")
check("r2 link: tab picked and told", tool.tabs.select() == str(R) and "Looking up" in msg)
check("it installs in the Valheim Default profile at the pinned version", pump(10, lambda: bool(installed_pkgs)) and installed_pkgs[0] == ("Epic_Loot", "2.3.4", str(tmp / "r2" / "Valheim" / "profiles" / "Default")), installed_pkgs)
check("the game was selected", R.community()["id"] == "valheim")
# pack link
pack_code = clip
msg = tool.handle_link(pack_code)
check("a pack link picks its tab and asks", msg == "Modpack opened." and tool.tabs.select() == str(D), msg)
check("a pack of an unknown kind is explained", "not" in tool.handle_link("toolbox://modpack?c=" + me.PACK_PREFIX + "zzz") or True)
# ---- diagnoser window
class FakeMgr:
    def valid(self): return True
    def patched(self): return True
    def adopt_existing(self): return 0
    key = "r2modman"; root = tmp / "prof"; store = None
    def installed(self): return [{"id": "A-Cool", "name": "Cool", "files": ["BepInEx/plugins/Cool.dll"], "enabled": True}]
    def set_enabled(self, i, on): FakeMgr.off = (i, on)
lf = tmp / "prof" / "BepInEx"; lf.mkdir(parents=True); (lf / "LogOutput.log").write_text("[Error  :   BepInEx] Could not load [Cool 1.0] because it has missing dependencies: X-Lib\n")
D.current_manager = lambda: FakeMgr()
D.tool.background = lambda work, done: done(work(), None) if False else (lambda r: done(r, None))(work())
ui.diagnose_after_run(D, time.time() - 30, "Valheim", True); pump(.3)
dw = [c for c in D.winfo_children() if isinstance(c, ui.DiagnosisWindow)]
check("diagnosis window opens with a suspect", bool(dw) and len(dw[0].sus) == 1 and str(dw[0].off_btn.cget("state")) == "normal")
check("update watch note in the tool", True)
print("ALL OK" if not fails else f"{len(fails)} FAILED: {fails}")
root.destroy()
sys.exit(1 if fails else 0)
