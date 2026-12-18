import json, os, sys, tempfile, time, zipfile
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app import core, launcher, killswitch as ks, modmgr_engine as me, theme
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
# a fake network
def zipf(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for n, c in files.items(): z.writestr(n, c)
LLQ = []
def fake_fetch(url, timeout=30):
    if "Mod/Index" in url or "Util/Search" in url:
        recs = [{"_idRow": i, "_sName": f"Mod {i}", "_aSubmitter": {"_sName": "bob"}, "_nLikeCount": i, "_tsDateModified": 1700000000 + i} for i in range(1, 4)]
        return json.dumps({"_aMetadata": {"_nRecordCount": 45}, "_aRecords": recs}).encode()
    if "ProfilePage" in url:
        return json.dumps({"_idRow": 1, "_sName": "Mod 1", "_sVersion": "2.0", "_sText": "A <b>nice</b> mod", "_aSubmitter": {"_sName": "bob"}, "_nDownloadCount": 1234,
                           "_aFiles": [{"_idRow": 5, "_sFile": "m.zip", "_nFilesize": 900, "_sDownloadUrl": "https://gamebanana.com/dl/5"}]}).encode()
    if "loverslab.com/search" in url:
        LLQ.append(url)
        return ("<h2 class='ipsStreamItem_title'><a href='https://www.loverslab.com/files/file/777-cool-mod/'> Cool LL Mod</a></h2>"
                "<p>Version 2.1</p><p><i></i> 55 downloads</p><div data-findTerm> a Deadlock skin </div>"
                "<h2 class='ipsStreamItem_title'><a href='https://www.loverslab.com/files/file/778-sims-outfit/'> Sims 4 Outfit</a></h2>"
                "<p><i></i> 900 downloads</p><div data-findTerm> cc for the Sims </div>").encode()
    if "experimental/community" in url:
        return json.dumps({"results": [{"identifier": "valheim", "name": "Valheim"}, {"identifier": "riskofrain2", "name": "Risk of Rain 2"}], "pagination": {"next_link": None}}).encode()
    if "cyberstorm/listing" in url:
        return json.dumps({"count": 2, "results": [{"namespace": "Own", "name": "Mod1", "description": "desc", "download_count": 9, "rating_count": 2, "categories": [], "icon_url": ""}]}).encode()
    if "package/Own/Mod1" in url:
        return json.dumps({"latest": {"version_number": "1.0.0", "download_url": "https://dl/own", "dependencies": ["Lib-Core-1.0.0"], "description": "x"}}).encode()
    if "package/Lib/Core" in url:
        return json.dumps({"latest": {"version_number": "1.1.0", "download_url": "https://dl/lib", "dependencies": []}}).encode()
    raise me.ModError("no " + url)
def fake_download(url, dest, progress=None, stop=None):
    dest = Path(dest); dest.parent.mkdir(parents=True, exist_ok=True)
    if progress: progress(50, 100); progress(100, 100)
    if "gamebanana" in url:
        zipf(dest, {"skin.vpk": "VPK"} if "deadlock" in str(dest) else {"x_P.pak": "P"})
    elif "own" in url: zipf(dest, {"Own.dll": "d"})
    else: zipf(dest, {"Lib.dll": "l"})
    return dest
me.fetch, me.download = fake_fetch, fake_download
me.steam_roots = lambda: []
dl = tmp / "Deadlock"; (dl / "game" / "citadel").mkdir(parents=True)
(dl / "game" / "citadel" / "gameinfo.gi").write_text("{\n\tGame\tcitadel\n\tGame\tcore\n}\n")
cw = tmp / "CW"; (cw / "U" / "Content" / "Paks").mkdir(parents=True)
r2 = tmp / "r2" / "RiskOfRain2" / "profiles" / "Default"; r2.mkdir(parents=True)
me.r2_data_dir = lambda: tmp / "r2"
root = tk.Tk(); root.geometry("1250x900+0+0")
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)  # SECRET_MM_BEFORE
app = launcher.Launcher(root); pump(.5)
check("the tool is in the menu", any(e["name"] == "Mod manager" for e in __import__("toolbox_app.registry", fromlist=["TOOLS"]).TOOLS))
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)
check("it opens", app.open_by_id("Mod manager")); pump(.6)
tool = app._opened_tool
check("it is the mod manager with six tabs", isinstance(tool, mm.ModManagerTool) and len(tool.tab_objs) == 6)
D, R, C = tool.tab_objs[:3]
# Deadlock
D.set_path(dl); pump(.2)
check("Installed is the first tab", D.nb.index(D.nb.select()) == 0 and D.nb.tab(0, "text") == "Installed" and D.nb.tab(1, "text") == "Browse mods")
D.nb.select(D.browse_page)
check("the Deadlock tab loads the first page of mods", pump(4, lambda: len(D.items) == 3) and D.pages == 3 and "Page 1 of 3" in D.page_label.cget("text"), D.page_label.cget("text"))
D.select_item(0)
check("picking a mod shows its details and files", pump(4, lambda: D.detail is not None) and D.title_var.get() == "Mod 1" and "A nice mod" in D.text.get("1.0", "end") and "m.zip" in D.file_box.get())
check("the install button is on", str(D.install_btn.cget("state")) == "normal")
D.install()
check("it installs the mod", pump(6, lambda: not D.busy and (dl / "game" / "citadel" / "addons" / "pak01_dir.vpk").exists()), D.status.cget("text"))
check("the game was told to read mods and the list shows it on", D.patched_ok if hasattr(D, "patched_ok") else "citadel/addons" in (dl / "game" / "citadel" / "gameinfo.gi").read_text())
pump(.3)
check("the installed list shows the mod", len(D.inst_ids) == 1 and D.inst.item("0")["values"][-1] == "on", D.inst.get_children())
D.inst.selection_set("0"); D.inst.event_generate("<<TreeviewSelect>>"); D.toggle()
check("switching it off", not (dl / "game" / "citadel" / "addons" / "pak01_dir.vpk").exists() and D.inst.item("0")["values"][-1] == "off")
mm.messagebox.askyesno = lambda *a, **k: True
D.inst.selection_set("0"); D.inst.event_generate("<<TreeviewSelect>>"); D.remove()
check("removing it", not any((dl / "game" / "citadel" / "addons").glob("pak*")) and not D.inst.get_children())
D.go(2)
check("the next page loads", pump(3, lambda: D.page == 2))
D.query.set("sk"); D.search()
check("a search goes back to page 1", pump(3, lambda: D.page == 1))
# wrong folder is refused politely
D.select_item(0); pump(3, lambda: D.detail is not None and not D.busy)
D.set_path(tmp); D.install()
check("a wrong game folder is refused with words", "not the Deadlock folder" in D.status.cget("text") and not D.busy, D.status.cget("text"))
# CrossWorlds
C.set_path(cw); C.go(1); pump(2, lambda: len(C.items) == 3)
C.select_item(0); pump(2, lambda: C.detail is not None); C.install()
check("CrossWorlds installs a pak into ~mods", pump(6, lambda: (cw / "U" / "Content" / "Paks" / "~mods" / "x_P.pak").exists()), C.status.cget("text"))
# r2modman
tool.tabs.select(R); root.update(); R.shown(); R.nb.select(R.browse_page)
check("the games load and the profile is found", pump(5, lambda: R.games and R.profile_box.get() == "Default") and R.game_box.get() == "Risk of Rain 2", (R.game_box.get(), R.profile_box.get()))
ok = pump(4, lambda: len(R.items) == 1)
check("its mods are listed", ok, (R.status.cget("text"), R.busy, R.games[:1], R.page_label.cget("text")))
R.select_item(0); pump(3, lambda: R.detail is not None)
check("the details tell what it needs", "Lib-Core-1.0.0" in R.text.get("1.0", "end"))
R.install()
check("it installs the mod and what it needs", pump(8, lambda: (r2 / "BepInEx/plugins/Own-Mod1/Own.dll").exists() and (r2 / "BepInEx/plugins/Lib-Core/Lib.dll").exists()), R.status.cget("text"))
pump(.3)
check("both are in the installed list and in r2modman's mods.yml", len(R.inst_ids) == 2 and [m["name"] for m in me.parse_mods_yml((r2 / "mods.yml").read_text())] == ["Lib-Core", "Own-Mod1"], R.inst_ids)
# the theme
pal = theme.LAST_PAL
tool_widgets = []
def walk(w):
    tool_widgets.append(w)
    for c in w.winfo_children(): walk(c)
walk(tool)
bad = [str(w) for w in tool_widgets if w.winfo_class() in ("Label", "Entry", "Text", "Button") and str(w.cget("bg")).lower() in ("#d9d9d9", "#ffffff", "white", "systembuttonface", "#ececec")]
check("everything follows the theme (no default grey/white widgets)", not bad, bad[:3])
check("the text box has the theme colours", D.text.cget("bg") == pal["surface"] and D.text.cget("fg") == pal["fg"], (D.text.cget("bg"), pal.get("surface")))
tool.tabs.select(D); D.select_item(0); pump(1.5)
import subprocess; subprocess.run(["import", "-window", "root", "/tmp/mm.png"])

# LoversLab is mixed in only when 18+ is on
from toolbox_app import system as _sys
_sys.set_setting("adult_content", False)
D.go(1); pump(3, lambda: not D.busy and D.items)
check("no LoversLab entries while 18+ is off", not any(i.get("source") == "loverslab" for i in D.items))
_sys.set_setting("adult_content", True)
D.go(1); pump(3, lambda: not D.busy and any(i.get("source") == "loverslab" for i in D.items))
ll = [i for i, it in enumerate(D.items) if it.get("source") == "loverslab"]
check("LoversLab entries are mixed in with 18+ on", bool(ll), D.status.cget("text"))
check("files of other games (Sims 4) are left out", not any("Sims" in i["name"] for i in D.items) and "deadlock" in LLQ[-1].lower(), LLQ[-1:])
if ll:
    D.select_item(ll[0]); pump(.3)
    check("a LoversLab entry cannot be installed, only opened", D.detail and D.detail["source"] == "loverslab" and str(D.install_btn.cget("state")) == "disabled" and str(D.page_btn.cget("state")) == "normal")
_sys.set_setting("adult_content", False)
print("LL DONE")
# modpacks through the UI
import base64, io, zipfile
D.set_path(dl); pump(.3, lambda: False); D.go(1); pump(.3); pump(3, lambda: not D.busy)
D.select_item(0); pump(3, lambda: D.detail is not None and not D.busy); D.install()
pump(8, lambda: not D.busy and len(D.inst_ids) == 1)
D.export_code(); print("ST", D.status.cget("text"), len(D.inst_ids)); root.update(); code = root.clipboard_get()
check("Copy code puts a TBMP1 code on the clipboard", code.startswith("TBMP1:"), code[:20])
import tempfile as _tf
pf = str(Path(_tf.mkdtemp()) / "a.toolboxpack")
mm.filedialog.asksaveasfilename = lambda **k: pf
D.export_file()
check("Export to file writes a pack", Path(pf).exists() and "toolbox_modpack" in Path(pf).read_text())
mm.messagebox.askyesno = lambda *a, **k: True
mm.messagebox.showwarning = lambda *a, **k: None
D.inst.selection_set("0"); D.inst.event_generate("<<TreeviewSelect>>"); D.remove()
check("mods removed before the import", not D.inst_ids)
D.begin_import(lambda: D.parse_code(code))
check("Import from code reinstalls the mod", pump(8, lambda: not D.busy and len(D.inst_ids) == 1), D.status.cget("text"))
D.inst.selection_set("0"); D.inst.event_generate("<<TreeviewSelect>>"); D.remove()
mm.filedialog.askopenfilename = lambda **k: pf
D.import_file()
check("Import from file reinstalls the mod", pump(8, lambda: not D.busy and len(D.inst_ids) == 1), D.status.cget("text"))
# r2modman profile code
x = "profileName: Fun\nmods:\n  - name: Own-Mod1\n    version:\n      major: 1\n      minor: 0\n      patch: 0\n    enabled: true\n"
bb = io.BytesIO(); zz = zipfile.ZipFile(bb, "w"); zz.writestr("export.r2x", x); zz.close()
r2code = "#r2modman\n" + base64.b64encode(bb.getvalue()).decode()
tool.tabs.select(R); R.shown(); pump(2)
import shutil as _sh; _sh.rmtree(r2 / "BepInEx", ignore_errors=True); (r2 / "toolbox_mods.json").unlink(missing_ok=True); (r2 / "mods.yml").unlink(missing_ok=True); R.manager = None
R.remember_game()
R.begin_import(lambda: R.parse_code(r2code))
check("an r2modman profile code installs its mods", pump(10, lambda: not R.busy and (r2 / "BepInEx/plugins/Own-Mod1/Own.dll").exists()), R.status.cget("text"))
print("PACK UI DONE")

# the grid shows the pictures
import io as _io
from PIL import Image as _Im
_buf = _io.BytesIO(); _Im.new("RGB", (400, 300), (200, 80, 30)).save(_buf, "PNG")
_old = me.fetch
me.fetch = lambda u, *a, **k: _buf.getvalue() if "img.test" in u else _old(u, *a, **k)
D.nb.select(D.browse_page); D.go(1); pump(.3); pump(3, lambda: not D.busy and D.items)
for it in D.items: it["thumb"] = "https://img.test/p.png"
D.fill_cards()
check("a card per mod, laid out in a grid", len(D.cards) == len(D.items) and len(D.cards) >= 3)
check("the pictures of the mods load into the cards", pump(4, lambda: len(D.photos) == len(D.items)), len(D.photos))
D.select_item(1); pump(.3)
check("the big picture shows for the picked mod", D.big_photo is not None)
root.update(); pump(.3)
import subprocess as _sp
_sp.run(["import", "-window", "root", "/tmp/mm_grid.png"], check=False)
me.fetch = _old

D.canvas.event_generate("<Enter>"); D.canvas.event_generate("<Leave>"); root.update()
check("the mod manager leaves the program's global mouse wheel alone", bool(root.bind_all("<MouseWheel>")), root.bind_all("<MouseWheel>"))
root.destroy()

sys.exit(1 if fails else 0)
sys.exit(1 if fails else 0)
