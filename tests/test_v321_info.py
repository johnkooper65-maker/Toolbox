import io, json, os, sys, tempfile, time, zipfile
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from PIL import Image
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
png = io.BytesIO(); Image.new("RGB", (800, 500), (200, 50, 50)).save(png, "PNG"); PNG = png.getvalue()
gb_version = {"v": "1.2"}
def fake_fetch(url, timeout=30):
    if url.endswith(".png") or "img" in url:
        return PNG
    if "ProfilePage" in url:
        return json.dumps({"_idRow": 77, "_sName": "Cool Skin", "_sVersion": gb_version["v"], "_sText": "Fresh <b>description</b> from the site", "_nDownloadCount": 1234, "_nLikeCount": 56,
                           "_aSubmitter": {"_sName": "bob"}, "_aRootCategory": {"_sName": "Skins"}, "_tsDateUpdated": 2000000000,
                           "_aPreviewMedia": {"_aImages": [{"_sBaseUrl": "https://img.x", "_sFile": "1.png"}, {"_sBaseUrl": "https://img.x", "_sFile": "2.png"}]},
                           "_aFiles": [{"_idRow": 1, "_sFile": "a.zip", "_nFilesize": 10, "_sDownloadUrl": "https://dl.x/a.zip"}]}).encode()
    if "Mod/Index" in url or "Util/Search" in url:
        return json.dumps({"_aMetadata": {"_nRecordCount": 0}, "_aRecords": []}).encode()
    if "experimental/community" in url:
        return json.dumps({"results": [], "pagination": {"next_link": None}}).encode()
    raise me.ModError("no " + url)
me.fetch = fake_fetch; me.steam_roots = lambda: []; me.r2_data_dir = lambda: None
downloads = []
def fake_download(url, dest, progress=None):
    downloads.append(url); Path(dest).parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest, "w") as z: z.writestr("new.vpk", "NEWVERSION")
    if progress: progress(1, 1)
me.download = fake_download
class FakeLL:
    def logged_in(s): return False
    def _text(s, url): return "<span data-role='versionNumber'>2.0</span>"
    def files(s, url): return [{"name": "f.zip", "url": "http://x/f"}]
    def download(s, url, dest, progress=None, **k):
        Path(dest).mkdir(parents=True, exist_ok=True); f = Path(dest) / "f.zip"
        with zipfile.ZipFile(f, "w") as z: z.writestr("ll.vpk", "LL2")
        return f
mm._LL = FakeLL()
root = tk.Tk(); root.geometry("1250x900+0+0")
def row(tab, mod_id): return str([str(m["id"]) for m in tab.inst_ids].index(str(mod_id)))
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
dl = tmp / "Deadlock"; (dl / "game/citadel").mkdir(parents=True)
(dl / "game/citadel/gameinfo.gi").write_text("{\n\tGame\tcitadel\n\tGame\tcore\n}\n")
D.set_path(dl); pump(.3)
mgr = D.current_manager()
def zipf(name, files):
    p = tmp / name
    with zipfile.ZipFile(p, "w") as z:
        for n, c in files.items(): z.writestr(n, c)
    return p
old_zip = zipf("old.zip", {"old.vpk": "OLD"})
mgr.install(77, "Cool Skin", old_zip, "1.0", "https://gamebanana.com/mods/77", extra={"source": "gamebanana", "gb_id": "77", "file": "a.zip", "author": "bob", "text": "Stored text from install time", "images": ["https://img.x/1.png"], "installed": 1000})
mgr.install("ll5", "LL Thing", zipf("ll.zip", {"x.vpk": "L1"}), "1.0", "https://www.loverslab.com/files/file/5-ll/", extra={"source": "loverslab", "file": "f.zip", "author": "LoversLab / amy"})
mgr.install("import-mine", "My own mod", zipf("mine.zip", {"y.vpk": "M"}), "", "", extra={"source": "imported"})
D.refresh_installed(); pump(.2)
check("installed list has 3 mods and the Update column", len(D.inst_ids) == 3 and "update" in D.inst["columns"] and [D.inst.item(i)["values"][2] for i in D.inst.get_children()] == ["", "", ""], [D.inst.item(i)["values"] for i in D.inst.get_children()])
check("Check for updates / Update / Update all buttons exist", D.check_btn.winfo_exists() and D.update_btn.winfo_exists() and D.update_all_btn.winfo_exists() and str(D.update_btn.cget("state")) == "disabled")
# ---- check
D.check_btn.invoke()
check("the check finishes", pump(6, lambda: not D.busy and D.updates), D.status.cget("text"))
rows = {D.inst.item(i)["values"][0]: D.inst.item(i)["values"][2] for i in D.inst.get_children()}
check("GameBanana mod: newer version shown", rows["Cool Skin"] == "Update: 1.2", rows)
check("LoversLab mod: its page says 2.0, installed 1.0", rows["LL Thing"] == "Update: 2.0", rows)
check("an imported mod is not checked (blank)", rows["My own mod"] == "", rows)
check("the status says how many", "2 updates available" in D.status.cget("text"), D.status.cget("text"))
D.inst.selection_set("2"); D.inst_pick()
check("Update is off for a mod with no update", str(D.update_btn.cget("state")) == "disabled")
D.inst.selection_set("0"); D.inst_pick()
check("Update is on for a mod with an update", str(D.update_btn.cget("state")) == "normal")
# ---- double-click opens the window
bb = D.inst.bbox("0")
class Ev: pass
ev = Ev(); ev.x = bb[0] + 5; ev.y = bb[1] + 5
D.inst_double(ev); pump(.4)
check("double-click opens the mod's window", len(D.info_wins) == 1)
win = list(D.info_wins.values())[0]
check("its title and creator", win.title_label.cget("text") == "Cool Skin" and "bob" in win.sub_label.cget("text"), win.sub_label.cget("text"))
check("the window says an update is waiting", any("Update available: 1.2" in w.cget("text") for w in win.facts.winfo_children() if isinstance(w, tk.Label)))
check("the fresh description arrives from the site", pump(4, lambda: "Fresh description from the site" in win.text.get("1.0", "end")), win.text.get("1.0", "end"))
check("pictures: two thumbnails and a big picture load", pump(5, lambda: len(win.big_photos) >= 1 and len(win.thumb_photos) == 2), (len(win.big_photos), len(win.thumb_photos)))
win.show(1); check("clicking the second picture shows it", pump(4, lambda: 1 in win.big_photos))
facts = " | ".join(w.cget("text") for w in win.facts.winfo_children() if isinstance(w, tk.Label))
check("facts: creator, category, downloads, state", all(x in facts for x in ("bob", "Skins", "1,234", "On", "Thunderstore" not in facts and "GameBanana")), facts)
check("files are listed", win.files_box.get(0) == "pak01_dir.vpk", win.files_box.get(0))
D.inst_double(ev); pump(.2)
check("double-clicking again does not open a second window", len(D.info_wins) == 1)
win.toggle_btn.invoke(); pump(.3)
check("Switch off from the window works and the window follows", not (mgr.addons / "pak01_dir.vpk").exists() and win.toggle_btn.cget("text") == "Switch on")
win.toggle_btn.invoke(); pump(.3)
if os.environ.get("SHOT"):
    import subprocess; win.geometry("+60+40"); pump(.8); subprocess.run(["import", "-window", "root", "/tmp/info_win.png"])
# ---- update from the window
win.update_btn.invoke()
check("updating from the window installs the new version", pump(6, lambda: not D.busy and D.updates["77"]["state"] == "ok") and downloads == ["https://dl.x/a.zip"], (downloads, D.status.cget("text")))
check("the new file is in the game and the version changed", (mgr.addons / "pak01_dir.vpk").read_text() == "NEWVERSION" and mgr.store.get(77)["version"] == "1.2", mgr.store.get(77))
check("the picture info of the old entry is kept and the creator stays", mgr.store.get(77)["author"] == "bob" and mgr.store.get(77)["images"], mgr.store.get(77))
check("the list says up to date", D.inst.item(row(D, 77))["values"][2] == "Up to date")
check("the window's Update button is off now", str(win.update_btn.cget("state")) == "disabled")
# ---- update all (LoversLab one)
D.update_all(); pump(6, lambda: not D.busy and D.updates["ll5"]["state"] == "ok")
check("Update all installs the LoversLab one too", (mgr.addons / "pak02_dir.vpk").exists() or any(p.read_text() == "LL2" for p in mgr.addons.glob("pak*.vpk")), D.status.cget("text"))
check("its version was recorded", mgr.store.get("ll5")["version"] == "2.0", mgr.store.get("ll5"))
# ---- disabled mod stays disabled after an update
gb_version["v"] = "1.5"
mgr.set_enabled(77, False); D.refresh_installed()
D.check_btn.invoke(); pump(5, lambda: not D.busy and D.updates.get("77", {}).get("latest") == "1.5")
D.inst.selection_set(row(D, 77)); D.inst_pick(); D.update_btn.invoke()
pump(6, lambda: not D.busy and D.updates["77"]["state"] == "ok")
check("a mod that was off stays off after an update", not [m for m in mgr.installed() if str(m["id"]) == "77"][0]["enabled"] and mgr.store.get(77)["version"] == "1.5", mgr.store.get(77))
# ---- imported mod window
win.close()
D.inst_double(type("E", (), {"x": D.inst.bbox(row(D, "import-mine"))[0] + 5, "y": D.inst.bbox(row(D, "import-mine"))[1] + 5})()); pump(.4)
w2 = list(D.info_wins.values())[0]
check("an imported mod's window explains there is no description", "not installed from a mod site" in w2.text.get("1.0", "end") and "Imported by you" in " ".join(x.cget("text") for x in w2.facts.winfo_children() if isinstance(x, tk.Label)))
check("no picture placeholder", w2.big.cget("text") == "No picture")
mm.messagebox.askyesno = lambda *a, **k: True
w2.remove_btn.invoke(); pump(.3)
check("Remove from the window removes it and closes the window", mgr.store.get("import-mine") is None and not D.info_wins)
# ---- the update check when the network fails
def boom(url, timeout=30): raise me.ModError("offline")
me.fetch = boom
D.check_btn.invoke(); pump(5, lambda: not D.busy)
check("an offline check does not crash and says so", "could not be checked" in D.status.cget("text") or "up to date" in D.status.cget("text").lower(), D.status.cget("text"))
# ---- Thunderstore tab: check + update through the profile
R.community = lambda: {"id": "riskofrain2", "name": "Risk of Rain 2", "loader": "bepinex", "on_pc": False, "steam_ids": [], "steam_path": "", "folder": ""}
R.game_changed(keep_page=True)
prof = R.ensure_profile() or R.make_profile("Default"); R.game_changed(keep_page=True)
rp = R.current_manager()
check("r2: have a profile manager", rp is not None, R.status.cget("text"))
pk = {"namespace": "Own", "name": "Mod1", "full_name": "Own-Mod1", "version": "1.0.0", "description": "d", "dependencies": [], "icon": "https://img.x/i.png"}
rp.install_package(pk, zipf("ts.zip", {"Mod1.dll": "d"}))
me.fetch = fake_fetch
def ts_get(url):
    if "package/Own/Mod1/" in url:
        return {"latest": {"version_number": "1.2.0", "download_url": "https://dl.x/own.zip", "dependencies": [], "description": "newer desc", "icon": "https://img.x/i.png"}, "total_downloads": 9}
    raise me.ModError("no")
me.get_json = ts_get
tool.tabs.select(R); R.nb.select(R.inst_page) if hasattr(R, "inst_page") else None; R.refresh_installed(); pump(.4)
R.check_btn.invoke(); pump(5, lambda: not R.busy and R.updates)
check("Thunderstore mod: update found by comparing versions", R.update_text(R.inst_ids[0]) == "Update: 1.2.0", R.updates)
me.ts_resolve = lambda ns, nm, have=(), **k: [{"namespace": ns, "name": nm, "full_name": f"{ns}-{nm}", "version": "1.2.0", "download_url": "https://dl.x/own.zip", "dependencies": [], "description": "newer desc", "icon": "", "website": ""}]
R.inst.selection_set("0"); R.inst_pick(); R.update_btn.invoke()
check("Thunderstore mod updates through the profile", pump(6, lambda: not R.busy and R.updates["Own-Mod1"]["state"] == "ok") and rp.store.get("Own-Mod1")["version"] == "1.2.0", (R.status.cget("text"), rp.store.get("Own-Mod1")))
R.inst_double(type("E", (), {"x": R.inst.bbox("0")[0] + 5, "y": R.inst.bbox("0")[1] + 5})()); pump(.4)
w3 = list(R.info_wins.values())[0]
check("its window says Thunderstore and shows the creator", "Thunderstore" in w3.sub_label.cget("text") and "Own" in w3.sub_label.cget("text"), w3.sub_label.cget("text"))
w3.close()
print("\nFAILS:", fails if fails else "none")
root.destroy(); sys.exit(1 if fails else 0)
