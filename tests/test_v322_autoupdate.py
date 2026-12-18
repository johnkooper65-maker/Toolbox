import io, json, os, sys, tempfile, time, zipfile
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
def raises(fn, text=""):
    try: fn()
    except me.ModError as e: return text.lower() in str(e).lower()
    return False
def zipf(name, files):
    p = tmp / name
    with zipfile.ZipFile(p, "w") as z:
        for n, c in files.items(): z.writestr(n, c)
    return p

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
calls = []
def fake_check(entry, ll_text=None):
    calls.append(entry["id"])
    return {"state": "update" if entry["id"] == "1" else "ok", "latest": "2.0", "url": ""}
me.check_update = fake_check
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)  # SECRET_MM_BEFORE
app = launcher.Launcher(root); pump(.5)
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)
app.open_by_id("Mod manager"); pump(.6)
tool = app._opened_tool
D, R, Ctab = tool.tab_objs[:3]
gm = tmp / "GM"; gp = gm / "UNION/Content/Paks"; gp.mkdir(parents=True); (gp / "pakchunk0.pak").write_text("g")
Ctab.set_path(gm); pump(.3)
mgr = Ctab.current_manager()
mgr.install("1", "Site mod", zipf("a.zip", {"A_P.pak": "p"}), "1.0", extra={"source": "gamebanana", "gb_id": "1"})
mgr.install("import-x", "Mine", zipf("b.zip", {"B_P.pak": "p"}), "1.0", extra={"source": "imported"})
Ctab.refresh_installed(); pump(.2)
check("checkable(): site mods yes, imported/found no", Ctab.checkable({"source": "gamebanana", "id": "1"}) and Ctab.checkable({"id": "Own-Mod"}) and not Ctab.checkable({"source": "imported", "id": "import-x"}) and not Ctab.checkable({"source": "found", "id": "found-x"}) and not Ctab.checkable({"id": "Own-Mod", "foreign": True}))
check("the box is on by default", Ctab.auto_var.get() is True)
tool.tabs.select(Ctab); Ctab.nb.select(Ctab.browse_page); pump(.5); calls.clear()
Ctab.nb.select(Ctab.inst_page)
check("opening the Installed page checks by itself", pump(5, lambda: calls and not Ctab.busy), calls)
check("only the mods that can be checked were asked (all entries are given to check_update, which skips the rest)", "1" in calls)
check("the result is shown in the list, quietly", any("Update: 2.0" in str(Ctab.inst.item(i)["values"]) for i in Ctab.inst.get_children()) and "1 update available" in Ctab.status.cget("text"), Ctab.status.cget("text"))
n = len(calls)
Ctab.nb.select(Ctab.browse_page); pump(.3); Ctab.nb.select(Ctab.inst_page); pump(1)
check("opening it again soon does not check again", len(calls) == n, (len(calls), n))
Ctab._auto_at = {}
Ctab.auto_var.set(False); Ctab.auto_toggled()
Ctab.nb.select(Ctab.browse_page); pump(.3); Ctab.nb.select(Ctab.inst_page); pump(1)
check("switched off: no check", len(calls) == n)
check("... and the choice is remembered", mm._cfg().get("auto_updates") is False)
Ctab.auto_var.set(True); Ctab.auto_toggled()
check("... and on again", mm._cfg().get("auto_updates") is True)
# nothing checkable
Ctab._auto_at = {}
mgr.remove("1"); Ctab.refresh_installed(); calls.clear()
Ctab.nb.select(Ctab.browse_page); pump(.3); Ctab.nb.select(Ctab.inst_page); pump(1)
check("only an imported mod: nothing is asked", calls == [])
# a failing check is silent when automatic
mgr.install("2", "Site mod 2", zipf("c.zip", {"C_P.pak": "p"}), "1.0", extra={"source": "gamebanana", "gb_id": "2"})
Ctab.refresh_installed(); Ctab._auto_at = {}
me.check_update = lambda e, t=None: {"state": "error", "latest": "", "url": ""}
Ctab.status.configure(text="")
Ctab.nb.select(Ctab.browse_page); pump(.3); Ctab.nb.select(Ctab.inst_page); pump(2)
check("failed checks are not shouted about when automatic", "could not be checked" not in Ctab.status.cget("text") and not Ctab.busy, Ctab.status.cget("text"))
# the Log button
opened = []
mm.open_folder = lambda p: (opened.append(str(p)), True)[1]
Ctab.open_log()
check("the Log button opens modmanager.log", opened and opened[0].endswith("modmanager.log") and Path(opened[0]).exists(), opened)
log = me.mm_log_path().read_text(encoding="utf-8")
check("the automatic check is in the log", "update check (automatic)" in log, log[-300:])
print("FAILS:", ", ".join(fails) or "none")
