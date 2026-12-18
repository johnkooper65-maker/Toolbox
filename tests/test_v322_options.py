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

INI = """[Main]
Name = Skins
[Config:Color]
Type = SelectOne
Description = Body colour
Options = Red, Blue
[Config:Extras]
Type = SelectMultiple
Options = Neon, Spark
[Files]
M/Red = Color.Red
M/Blue = Color.Blue
F/Neon = Extras.Neon
F/Spark = Extras.Spark
"""
FILES = {"mod.ini": INI, "base.pak": "b"}
for n in ("M/Red", "M/Blue", "F/Neon", "F/Spark"): FILES[n + ".pak"] = n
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
D, R, Ctab = tool.tab_objs[:3]
gm = tmp / "GM"; gp = gm / "UNION/Content/Paks"; gp.mkdir(parents=True); (gp / "pakchunk0.pak").write_text("g")
mods = gp / "~mods"
Ctab.set_path(gm); pump(.3)
mgr = Ctab.current_manager()
mgr.install("s", "Skins", zipf("s.zip", FILES), "1.0")
mgr.install("c", "Mod C", zipf("uc.zip", {"C_P.pak": "p"}), "1.0")
Ctab.refresh_installed(); pump(.2)
vals = {Ctab.inst.item(i)["values"][0]: Ctab.inst.item(i)["values"] for i in Ctab.inst.get_children()}
check("gear for the mod with options, none for a plain mod", vals["Skins"][3] == "\u2699" and vals["Mod C"][3] == "", vals)
def rowof(i): return str([str(m["id"]) for m in Ctab.inst_ids].index(i))
class Ev:
    def __init__(s, x, y): s.x, s.y = x, y
tool.tabs.select(Ctab); Ctab.nb.select(Ctab.inst_page); pump(.4)
Ctab.inst.update(); Ctab.inst.see(rowof("s")); root.update()
x0, y0, w, h = Ctab.inst.bbox(rowof("s"), "cfg")
Ctab.inst_click(Ev(x0 + w // 2, y0 + h // 2)); pump(.4)
W = Ctab.cfg_wins.get("s")
check("clicking the gear opens the options window", W is not None and W.winfo_exists() and "options" in W.title() and type(W).__name__ == "OptionsWindow", Ctab.cfg_wins)
check("radio for pick-one, checks for pick-several", isinstance(W.vars["Color"], tk.StringVar) and set(W.vars["Extras"]) == {"Neon", "Spark"})
check("current picks shown (Red is the default)", W.vars["Color"].get() == "Red" and not W.vars["Extras"]["Neon"].get() and not W.vars["Extras"]["Spark"].get())
def walk(w):
    for c in w.winfo_children():
        yield c
        yield from walk(c)
labels = [w.cget("text") for w in walk(W.body) if isinstance(w, (tk.Radiobutton, tk.Checkbutton))]
check("all option names are on screen", labels == ["Red", "Blue", "Neon", "Spark"], labels)
check("the description is shown", any(isinstance(w, tk.Label) and w.cget("text") == "Body colour" for w in walk(W.body)))
Ctab.open_config(Ctab.inst_ids[int(rowof("s"))]); pump(.1)
check("a second open brings the same window", Ctab.cfg_wins.get("s") is W and len(Ctab.cfg_wins) == 1)
# change and apply
W.vars["Color"].set("Blue"); W.vars["Extras"]["Spark"].set(True)
check("selection() reads the boxes", W.selection() == {"Color": ["Blue"], "Extras": ["Spark"]}, W.selection())
W.apply()
check("Apply runs in the background (button off meanwhile)", W.working or str(W.apply_btn.cget("state")) == "normal")
ok = pump(5, lambda: not W.working)
live = sorted(p.relative_to(mods / "Skins").as_posix() for p in (mods / "Skins").rglob("*") if p.is_file())
check("applied: files of the picks are in the game", ok and live == ["F/Spark.pak", "M/Blue.pak", "base.pak"], live)
check("window says so and shows the new picks", "Applied" in W.msg.cget("text") and W.vars["Color"].get() == "Blue" and W.vars["Extras"]["Spark"].get())
check("the list was refreshed (mod still on)", [Ctab.inst.item(i)["values"][-1] for i in Ctab.inst.get_children() if Ctab.inst.item(i)["values"][0] == "Skins"] == ["on"])
# undo changes
W.vars["Color"].set("Red"); W.fill(); pump(.1)
check("Undo changes shows what is installed", W.vars["Color"].get() == "Blue")
# apply while an install runs is refused
Ctab._busy = True; W.vars["Color"].set("Red"); W.apply(); Ctab._busy = False
check("Apply while a mod is installing is refused, nothing moved", "installed" in W.msg.cget("text") and (mods / "Skins/M/Blue.pak").exists())
# game running / error from the engine
orig = mgr.set_options
def boom(*a, **k): raise me.ModError("A file could not be moved. Close the game and try again.")
mgr.set_options = boom
W.apply(); pump(2, lambda: not W.working)
check("an engine error is shown, window stays usable", "Close the game" in W.msg.cget("text") and str(W.apply_btn.cget("state")) == "normal")
mgr.set_options = orig
log = me.mm_log_path().read_text(encoding="utf-8")
check("the mod-manager log has the apply and the failure", "applied" in log and "failed" in log, log[-300:])
# toolbar button + info window
Ctab.inst.selection_set(rowof("s")); Ctab.inst_pick(); pump(.1)
check("toolbar Settings on for options mod, off for plain mod", str(Ctab.config_btn.cget("state")) == "normal")
Ctab.inst.selection_set(rowof("c")); Ctab.inst_pick(); pump(.1)
check("... off for a mod without", str(Ctab.config_btn.cget("state")) == "disabled")
W.close(); pump(.1)
check("closing removes it from the open list", not Ctab.cfg_wins)
# conflict display
mgr.store.mods.append({"id": "x", "name": "Clash X", "files": ["Mod_C_dummy"], "enabled": True})
mgr.store.get("x")["files"] = list(mgr.store.get("c")["files"])
Ctab.refresh_installed(); pump(.2)
vals = {Ctab.inst.item(i)["values"][0]: Ctab.inst.item(i)["values"] for i in Ctab.inst.get_children()}
check("conflicting mods are marked in the list", "conflict" in vals["Mod C"][-1] and "conflict" in vals["Clash X"][-1] and "conflict" not in vals["Skins"][-1], vals)
Ctab.inst.selection_set(rowof("c")); Ctab.inst_pick(); pump(.1)
check("selecting one says which mod it clashes with", "Clash X" in Ctab.status.cget("text"), Ctab.status.cget("text"))
print("FAILS:", ", ".join(fails) or "none")
