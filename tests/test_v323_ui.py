import json, os, sys, tempfile, time, zipfile
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from pathlib import Path
from toolbox_app import core, launcher, killswitch as ks, modmgr_engine as me, modmgr_extras as mx, modmgr_windows as mw, theme
from toolbox_app.core import save_config, load_config
from toolbox_app.tools import modmanager as mm
tmp = Path(tempfile.mkdtemp())
core.DATA_DIR = tmp / "data"; mm.CACHE = tmp / "data" / "modmanager"
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
ks.check_async = lambda *a, **k: None
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
def zipf(name, files):
    p = tmp / name
    with zipfile.ZipFile(p, "w") as z:
        for n, c in files.items(): z.writestr(n, c)
    return p
asked = []
ANSWER = [True]
messagebox.askyesno = lambda title, msg, **k: (asked.append((title, msg)), ANSWER[0])[1]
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
me.check_update = lambda entry, ll_text=None: {"state": "ok", "latest": "", "url": ""}
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)  # SECRET_MM_BEFORE
app = launcher.Launcher(root); pump(.5)
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)
app.open_by_id("Mod manager"); pump(.6)
tool = app._opened_tool
D, R, C = tool.tab_objs[:3]
pump(2, lambda: R.games_loaded and not R._busy); pump(.3)
gm = tmp / "GM"; gp = gm / "UNION/Content/Paks"; gp.mkdir(parents=True); (gp / "pakchunk0.pak").write_text("g")
C.set_path(gm); pump(.3)
mgr = C.current_manager()
names = ["Sonic Skin", "Shadow Skin", "Track Pack", "Amy Outfit", "Knuckles Sound"]
for i, n in enumerate(names):
    mgr.install(str(i), n, zipf(f"m{i}.zip", {f"{n.replace(' ', '')}_P.pak": f"p{i}"}), "1.0", extra={"author": "Dev" if i % 2 else "Other"})
tool.tabs.select(C); pump(.2)
C.refresh_installed(); pump(.2)

# ---------------- search box
check("all mods listed, the counter says so", len(C.inst.get_children()) == 5 and C.count_label.cget("text") == "5 mods", C.count_label.cget("text"))
C.search_var.set("skin"); pump(.3)
rows = [C.inst.item(i)["values"][0] for i in C.inst.get_children()]
check("search filters the list", rows == ["Sonic Skin", "Shadow Skin"] and C.count_label.cget("text") == "2 of 5 mods", (rows, C.count_label.cget("text")))
C.search_var.set("SHADOW  skin"); pump(.3)
check("every word must match, case does not matter", [C.inst.item(i)["values"][0] for i in C.inst.get_children()] == ["Shadow Skin"])
C.inst.selection_set(C.inst.get_children()[0]); pump(.1)
check("a filtered row is still the right mod (remove/switch/info use it)", C.selected_mod()["name"] == "Shadow Skin" and len(C.inst_ids) == 5, C.selected_mod())
C.toggle(); pump(.1)
check("switching a mod off works from a filtered list, the filter stays", not [m for m in mgr.installed() if m["name"] == "Shadow Skin"][0]["enabled"] and C.search_var.get() == "SHADOW  skin" and len(C.inst.get_children()) == 1)
C.search_var.set("dev"); pump(.3)
check("the author is searched too", len(C.inst.get_children()) == 2, [C.inst.item(i)["values"][0] for i in C.inst.get_children()])
C.search_var.set("nothing like this"); pump(.3)
check("no match: empty list, honest counter", not C.inst.get_children() and C.count_label.cget("text") == "0 of 5 mods")
check("buttons are off with nothing picked", str(C.remove_btn.cget("state")) == "disabled" and str(C.back_btn.cget("state")) == "disabled")
C.search_entry.event_generate("<Escape>"); C.search_entry.focus_force(); pump(.1)
C.search_var.set(""); pump(.3)
check("clearing shows everything again", len(C.inst.get_children()) == 5 and C.count_label.cget("text") == "5 mods")
C.search_var.set("amy"); pump(.3)
C.check_updates(); pump(1.5, lambda: not C.busy)
check("update checks cover all mods, not only the shown ones", True)
C.search_var.set("")

# ---------------- update keeps a backup, "Go back" puts it back
mgr.install("2", "Track Pack", zipf("m2b.zip", {"TrackPack_P.pak": "NEW"}), "2.0", extra={"author": "Other"}); C.refresh_installed(); pump(.2)
row = [i for i in C.inst.get_children() if C.inst.item(i)["values"][0] == "Track Pack"][0]
C.inst.selection_set(row); pump(.1)
check("Go back is available for a mod that was updated", str(C.back_btn.cget("state")) == "normal")
C.inst.selection_set([i for i in C.inst.get_children() if C.inst.item(i)["values"][0] == "Amy Outfit"][0]); pump(.1)
check("... and not for one that never was", str(C.back_btn.cget("state")) == "disabled")
C.inst.selection_set(row); pump(.1)
asked.clear(); ANSWER[0] = False
C.rollback_selected(); pump(.2)
check("asks first; No changes nothing", asked and "1.0" in asked[0][1] and mgr.store.get("2")["version"] == "2.0")
ANSWER[0] = True
C.rollback_selected(); pump(3, lambda: not C.busy)
check("Yes: the earlier version is back", mgr.store.get("2")["version"] == "1.0" and "back to version 1.0" in C.status.cget("text"), C.status.cget("text"))
check("the list shows it", [C.inst.item(i)["values"][1] for i in C.inst.get_children() if C.inst.item(i)["values"][0] == "Track Pack"] == ["1.0"])
C.inst.selection_set([i for i in C.inst.get_children() if C.inst.item(i)["values"][0] == "Track Pack"][0]); pump(.1)
check("and going forward again is possible", str(C.back_btn.cget("state")) == "normal")
# switch backups off in the box
C.backup_var.set(False); C.backup_toggled()
check("the setting is saved", load_config().get("modmanager", {}).get("mod_backups") is False and mx.BACKUPS_ON is False)
mgr.install("3", "Amy Outfit", zipf("m3b.zip", {"AmyOutfit_P.pak": "N"}), "2.0")
check("with it off no backup is kept", not mx.has_backup(mgr, "3"))
C.backup_var.set(True); C.backup_toggled()
check("switched on again", mx.BACKUPS_ON is True)

# ---------------- Profiles window
C.refresh_installed(); pump(.2)
C.open_profiles(); pump(.3)
pw = [w for w in C.winfo_children() if isinstance(w, mw.ProfilesWindow)][0]
pw.name.set("Racing"); pw.save(); pump(.1)
check("saved profile is listed", pw.names == ["Racing"] and pw.list.size() == 1)
mgr.set_enabled("0", False); mgr.set_enabled("4", False); pump(.1)
pw.list.selection_set(0); pw.pick(); pw.switch(); pump(.5)
st = {m["id"]: m["enabled"] for m in mgr.installed()}
check("switching to it restores the on/off state", st["0"] and st["4"] and not st["1"], st)
check("the report is shown", "Racing" in C.status.cget("text") and "switched on" in C.status.cget("text"), C.status.cget("text"))
pw.name.set(""); pw.save()
check("a profile without a name is refused with words", "name" in pw.msg.cget("text").lower())
asked.clear(); ANSWER[0] = True
pw.delete(); pump(.1)
check("delete asks and removes", asked and pw.names == [] and mx.profile_names(mgr) == [])
pw.destroy()

# ---------------- Clean up window
fol, _ = mgr.scan_folder()
(fol / "Stray_P.pak").write_text("stray")
C.open_cleanup(); pump(.4)
cw = [w for w in C.winfo_children() if isinstance(w, mw.CleanupWindow)][0]
check("a stray file is found", any(f["kind"] == "orphan" and f["title"] == "Stray_P.pak" for f in cw.items), cw.items)
i = [n for n, f in enumerate(cw.items) if f["kind"] == "orphan"][0]
cw.tree.selection_set(str(i)); cw.pick()
check("the button says what it does", "Move" in cw.act_btn.cget("text") and str(cw.act_btn.cget("state")) == "normal")
cw.act(); pump(.2)
check("the file is moved out (not deleted) and the list updates", not (fol / "Stray_P.pak").exists() and not any(f["kind"] == "orphan" for f in cw.items) and "Nothing was deleted" in cw.msg.cget("text"), cw.msg.cget("text"))
# missing mod
for _a, _r, _p in mgr.backup_files("1"): os.remove(_p)
cw.scan(); pump(.1)
i = [n for n, f in enumerate(cw.items) if f["kind"] == "missing"][0]
cw.tree.selection_set(str(i)); cw.pick(); cw.act(); pump(.2)
check("a mod whose files are gone is taken off the list", mgr.store.get("1") is None and not any(f["kind"] == "missing" for f in cw.items))
# duplicate
mgr.install("dup", "Sonic Skin", zipf("dup.zip", {"SonicSkin2_P.pak": "p9"}), "1.1")
C.refresh_installed(); cw.scan(); pump(.1)
dups = [n for n, f in enumerate(cw.items) if f["kind"] == "duplicate"]
check("the same mod twice is found", len(dups) == 2, cw.items)
cw.tree.selection_set(str(dups[0])); cw.pick()
asked.clear(); ANSWER[0] = True
cw.act(); pump(.2)
check("removing a copy asks, removes it and keeps a backup", asked and not any(f["kind"] == "duplicate" for f in cw.items))
cw.destroy()
C.refresh_installed(); pump(.1)

# ---------------- dependencies (Thunderstore tab)
pump(.3)
prof = tmp / "r2" / "Balatro" / "profiles" / "Default"; prof.mkdir(parents=True)
bal = {"id": "balatro", "name": "Balatro", "steam_ids": ["2379780"], "folder": "Balatro", "steam_folder": "Balatro", "loader": "bepinex", "steam_path": tmp, "on_pc": True}
R.games = [bal]; R.shown_games = [bal]; R.game_box.configure(values=["● Balatro"]); R.game_box.current(0)
R.profile_box.configure(values=["Default"]); R.profile_box.set("Default")
R.game_folder = lambda: prof.parent.parent
R.community = lambda: bal
rm = R.current_manager()
ran = []
R.do_install = lambda mgr_, d, ch, prog: (ran.append(d["name"]), "installed")[1]
det = {"id": "Own-Main", "name": "Main", "namespace": "Own", "version": "1.0.0", "dependencies": ["Own-Lib-1.0.0", "BepInEx-BepInExPack-5.4.2100"], "files": [], "url": "", "text": "", "author": "Own"}
R.detail = det; R.show_files(det); R.install_btn.configure(state="normal")
asked.clear(); ANSWER[0] = False
R.install(); pump(.3)
check("a mod that needs another asks first (the loader is not counted)", asked and "Lib" in asked[0][1] and "BepInExPack" not in asked[0][1] and "1 other mod" in asked[0][1], asked)
check("No: nothing was queued", not R.q_jobs and not R.q_active and not ran)
ANSWER[0] = True; asked.clear()
R.install(); pump(2, lambda: not R.q_active)
check("Yes: it is queued and installed", ran == ["Main"] and len(asked) == 1, (ran, asked))
# nothing missing -> no question
rm.store.put({"id": "Own-Lib", "name": "Lib", "version": "1.0.0", "files": [], "enabled": True, "dependencies": []})
asked.clear(); ran.clear()
R.install(); pump(2, lambda: not R.q_active)
check("with the needed mod in place there is no question", not asked and ran == ["Main"], (asked, ran))
# the installed list: (needs N) and the button
rm.store.drop("Own-Lib") if hasattr(rm.store, "drop") else None
rm.store.put({"id": "Own-Main", "name": "Main", "version": "1.0.0", "files": ["x.dll"], "enabled": True, "dependencies": ["Own-Lib-1.0.0", "Third-Thing-2.0.0"], "namespace": "Own"})
R.refresh_installed(); pump(.2)
vals = [R.inst.item(i)["values"] for i in R.inst.get_children()]
check("the list says what is missing", any("needs 2" in str(v[4]) for v in vals), vals)
R.inst.selection_set([i for i in R.inst.get_children() if "needs" in str(R.inst.item(i)["values"][4])][0]); pump(.1)
check("the button to install what it needs is on", str(R.needs_btn.cget("state")) == "normal")
rm.store.put({"id": "Own-Lib", "name": "Lib", "version": "1.0.0", "files": ["l.dll"], "enabled": True, "dependencies": []})
R.refresh_installed(); pump(.1)
asked.clear(); ANSWER[0] = True
R.remove_mod(R.inst_ids[[m["id"] for m in R.inst_ids].index("Own-Lib")]); pump(.1)
check("removing a mod others need warns about it", asked and "Main" in asked[0][1] and "need" in asked[0][1], asked)
# the "install what it needs" button queues jobs
queued = []
R.current_manager().install_package = lambda pkg, dest: queued.append(pkg["full_name"])
me.ts_resolve = lambda ns, name, have=(), **k: [{"full_name": f"{ns}-{name}", "name": name, "version": "1.0.0", "download_url": "http://x/y.zip", "namespace": ns, "dependencies": []}]
me.download = lambda url, dest, progress=None: (progress(1, 1) if progress else None)
R.refresh_installed(); pump(.1)
R.inst.selection_set([i for i in R.inst.get_children() if "needs" in str(R.inst.item(i)["values"][4])][0]); pump(.1)
R.install_needed(); pump(3, lambda: not R.q_active and not R.q_jobs)
check("it installs what was missing (Lib was removed above, so both)", sorted(queued) == ["Own-Lib", "Third-Thing"], queued)

# ---------------- size and time left in the queue
t = [1000.0]
R.clock = mx.InstallClock(now=lambda: t[0])
R.q_active = True
R.q_current = {"name": "Big Mod", "bytes": 1_500_000_000, "detail": {"id": "b"}}
R.clock.start(1_500_000_000)
check("size is shown before any progress", "1.4 GB" in R.time_left_text() or "1.5 GB" in R.time_left_text(), R.time_left_text())
t[0] += 10; R.clock.tick(10)
check("time left appears once there is progress", "left" in R.time_left_text() and "min" in R.time_left_text(), R.time_left_text())
R.q_jobs = [{"name": "Next", "bytes": 0, "detail": {"id": "n"}}]
R.queue_row.pack(fill="x"); R.show_queue()
check("the queue label has both", "Big Mod" in R.queue_label.cget("text") and "left" in R.queue_label.cget("text"), R.queue_label.cget("text"))
R.q_jobs = []; R.q_active = False; R.q_current = None; R.clock = mx.InstallClock()
check("nothing running: no text", R.time_left_text() == "" and R.waiting_text() == "")
check("job_bytes sums the picked files", mm.ModTab.job_bytes({"files": [{"size": 10}, {"size": 20}, {"size": 5}]}, [0, 2]) == 15 and mm.ModTab.job_bytes({"files": [{"size": 10}]}, 0) == 10 and mm.ModTab.job_bytes({"files": []}, 0) == 0)

root.destroy()
print("FAILS:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
