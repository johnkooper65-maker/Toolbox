"""33.0: the Minecraft tab of the Mod manager (window): profiles, browsing, installing with what a mod needs, updates, packs."""
import os, sys, tempfile, time, zipfile
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["USERPROFILE"] = os.environ["HOME"]; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox")); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tkinter as tk
from tkinter import messagebox, filedialog
from pathlib import Path
from toolbox_app import core, launcher, killswitch as ks, mc_engine as mc, modmgr_engine as me, modmgr_extras as mx
from toolbox_app.core import save_config, load_config
from toolbox_app.tools import modmanager as mm
import mcfake
tmp = Path(tempfile.mkdtemp())
core.DATA_DIR = tmp / "data"; mm.CACHE = tmp / "data" / "modmanager"
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
ks.check_async = lambda *a, **k: None
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
asked = []
ANSWER = [True]
messagebox.askyesno = lambda title, msg, **k: (asked.append((title, msg)), ANSWER[0])[1]
messagebox.showwarning = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None
root = tk.Tk(); root.geometry("1250x900+0+0")
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
me.steam_roots = lambda: []
me.r2_data_dir = lambda: None
mm.R2ModmanTab.load_games = staticmethod(lambda: [])
def settle(t=10):
    pump(.2); pump(t, lambda: not M._busy and not M.q_active and not M.q_jobs); pump(.3)
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)  # SECRET_MM_BEFORE
app = launcher.Launcher(root); pump(.5)
__import__("toolbox_app.system", fromlist=["x"]).set_setting("secret_modmanager", True)
app.open_by_id("Mod manager"); pump(.6)
tool = app._opened_tool
M = tool.tab_objs[3]
check("the Mod manager has the Minecraft tab", isinstance(M, mm.MinecraftTab) and tool.TABS[3][0] == "minecraft" and tool.tabs.tab(M, "text") == "Minecraft (Modrinth)")
tool.tabs.select(M); pump(.5)
check("no profile yet: the window says what to do", M.profile_box.get() == "" and "New profile" in M.where_label.cget("text") and M.current_manager() is None, M.where_label.cget("text"))
M.go(1); pump(.2)
check("browsing without a profile asks for one", "profile" in M.status.cget("text").lower(), M.status.cget("text"))
M.install(); pump(.1)

# ---------------- a profile
M.ask_new_profile = lambda: ("", "fabric", "1.20.1")
M.new_profile(); pump(.2)
check("an empty name is refused with words", "name" in M.status.cget("text").lower() and M.profile_box.get() == "", M.status.cget("text"))
M.ask_new_profile = lambda: ("Survival", "fabric", "1.20.1")
M.new_profile(); pump(.5)
check("the profile exists and is picked", M.profile_box.get() == "Survival" and (mm.CACHE / "minecraft" / "Survival" / "mods").is_dir(), M.profile_box.get())
check("the window shows the loader and the version", M.where_label.cget("text").startswith("Fabric 1.20.1"), M.where_label.cget("text"))
M.ask_new_profile = lambda: ("Survival", "forge", "1.20.1")
M.new_profile(); pump(.2)
check("the same name twice is refused", "already exists" in M.status.cget("text"), M.status.cget("text"))

# ---------------- the real dialog (loader list, version list)
win = []
orig_wait = M.wait_window
def fake_wait(w):
    win.append(w); root.update()
    # fill in the dialog like a person and press Create
    entries = [c for c in w.winfo_children()[0].winfo_children()]
    name = next(c for c in entries if isinstance(c, tk.Entry)); name.insert(0, "Dialog pack")
    combos = [c for c in entries if c.winfo_class() == "TCombobox"]
    combos[0].current(3)                                        # Quilt
    pump(.6, lambda: "1.21" in list(combos[1]["values"]))
    win.append(list(combos[1]["values"]))
    combos[1].set("1.21")
    next(c for c in w.winfo_children()[1].winfo_children() if c.cget("text") == "Create").invoke()
M.wait_window = fake_wait
M.ask_new_profile = type(M).ask_new_profile.__get__(M)
M.new_profile(); pump(.4)
M.wait_window = orig_wait
check("the dialog lists the loaders and the versions from Modrinth", win and win[1][:2] == ["1.21", "1.20.1"], win[1:] if len(win) > 1 else win)
check("the dialog made a Quilt 1.21 profile", M.profile_box.get() == "Dialog pack" and M.current_manager().loader == "quilt" and M.current_manager().mc_version == "1.21", M.where_label.cget("text"))
M.profile_box.set("Survival"); M.profile_changed(); pump(.3)
check("switching profile shows that profile", M.where_label.cget("text").startswith("Fabric 1.20.1") and M.current_manager().name == "Survival")

# ---------------- browsing
mcfake.HIDE_ALPHA_11[0] = True
M.nb.select(M.browse_page); pump(1.5, lambda: M.items)
check("the browser lists Modrinth mods for the profile", [i["name"] for i in M.items][:2] == ["Alpha Mod", "Lib Mod"] and len(M.items) == 5, [i["name"] for i in M.items])
check("only Fabric mods were asked for", any("categories%3Afabric" in u for u in mcfake.requests if "/search" in u), [u for u in mcfake.requests if "/search" in u][-1:])
check("the sort list is Modrinth's", [M.sort_box.cget("values")[i] for i in range(2)] == ["Most downloaded", "Relevance"])
M.select_item(0); pump(1.2, lambda: M.detail)
check("the details show the mod, the version for this profile and the page", M.detail and M.detail["name"] == "Alpha Mod" and M.detail["version"] == "1.0" and M.detail["url"].endswith("/mod/alpha"), M.detail)
check("the file box names the version", "1.0" in M.file_box.get(), M.file_box.get())
check("Open page is on", str(M.page_btn.cget("state")) == "normal")
# a mod with no version for the profile
beta = next(i for i in M.items if i["name"] == "Beta Mod"); M.select_item(M.items.index(beta)); pump(1, lambda: M.detail and M.detail["name"] == "Beta Mod")
asked.clear(); M.install(); settle()
check("a mod that needs something without a version for the profile is not installed, and says so", "Missing Lib" in M.status.cget("text") and not M.q_jobs and not M.q_active and
      not M.current_manager().store.mods, M.status.cget("text"))

# ---------------- install with what it needs
M.select_item(0); pump(1.2, lambda: M.detail and M.detail["name"] == "Alpha Mod")
asked.clear(); ANSWER[0] = False
M.install(); pump(3, lambda: asked)
check("it names the mod that is needed and asks first", asked and asked[0][0] == "This mod needs other mods" and "Lib Mod" in asked[0][1] and "Alpha Mod" in asked[0][1], asked)
pump(.3)
check("saying no installs nothing", not M.q_active and not M.current_manager().store.mods and "was not installed" in M.status.cget("text"), M.status.cget("text"))
ANSWER[0] = True; asked.clear()
M.install(); pump(.5); settle()
mgr = M.current_manager()
check("saying yes installs the mod and the mod it needs", {m["id"] for m in mgr.store.mods} == {"mr-ALPHA001", "mr-LIBMOD01"} and "(and 1 it needs)" in M.status.cget("text"), (M.status.cget("text"), [m["id"] for m in mgr.store.mods]))
check("the jars are in the profile's own mods folder", sorted(p.name for p in (mgr.mods_dir).iterdir()) == ["alpha-1.0.jar", "lib-2.0.jar"])
check("the other profile was not touched", not list((mm.CACHE / "minecraft" / "Dialog pack" / "mods").iterdir()))
M.nb.select(M.inst_page); pump(.4)
rows = [M.inst.item(i)["values"] for i in M.inst.get_children()]
check("the installed list shows both with their versions and state", sorted((r[0], str(r[1]), r[-1]) for r in rows) == [("Alpha Mod", "1.0", "on"), ("Lib Mod", "2.0", "on")], rows)
asked.clear(); M.nb.select(M.browse_page); pump(.2); M.select_item(0); pump(1, lambda: M.detail); M.install(); pump(.8); settle()
check("installing it again does not ask for what is already there", not asked, asked)

# ---------------- updates
M.nb.select(M.inst_page); pump(.3)
M.check_updates(); pump(3, lambda: not M._busy)
check("no update yet", "up to date" in M.status.cget("text").lower(), M.status.cget("text"))
mcfake.HIDE_ALPHA_11[0] = False
M.check_updates(); pump(3, lambda: not M._busy and "update" in M.status.cget("text"))
check("the update check finds Alpha 1.1", M.has_update(next(m for m in M.inst_ids if m["id"] == "mr-ALPHA001")) and "1 update" in M.status.cget("text"), M.status.cget("text"))
check("the Update column says so", any("1.1" in str(M.inst.item(i)["values"]) or "update" in str(M.inst.item(i)["values"]).lower() for i in M.inst.get_children()))
M.update_all(); pump(5, lambda: not M.q_active and not M._busy and mgr.store.get("mr-ALPHA001")["version"] == "1.1")
pump(1)
check("Update all installed 1.1 and kept the old one", mgr.store.get("mr-ALPHA001")["version"] == "1.1" and [b["meta"]["version"] for b in mx.list_backups(mgr, "mr-ALPHA001")] == ["1.0"], M.status.cget("text"))
# switch off / remove
M.inst.selection_set(next(i for i in M.inst.get_children() if M.inst.item(i)["values"][0] == "Lib Mod")); pump(.1)
M.toggle(); pump(.2)
check("Switch off renames the jar", (mgr.mods_dir / "lib-2.0.jar.disabled").exists())
M.inst.selection_set(next(i for i in M.inst.get_children() if M.inst.item(i)["values"][0] == "Lib Mod")); pump(.1)
M.toggle(); pump(.2)
check("Switch on puts it back", (mgr.mods_dir / "lib-2.0.jar").exists())

# ---------------- packs
M.clipboard_clear()
M.export_code(); pump(.2)
code = M.clipboard_get()
check("Export code copies a code with the Modrinth mods", code.startswith("TBMP1:") and "2 mods" in M.status.cget("text"), M.status.cget("text"))
pf = tmp / "pack.toolboxpack"
filedialog.asksaveasfilename = lambda **k: str(pf)
M.export_file(); pump(.2)
check("Export file writes the pack", pf.exists() and me.pack_from_file(pf)["loader"] == "fabric")
# import into the Quilt profile: it fits (quilt runs fabric mods)
M.profile_box.set("Dialog pack"); M.profile_changed(); pump(.3)
asked.clear(); ANSWER[0] = True
M.begin_import(lambda: me.code_to_pack(code)); pump(2, lambda: asked)
check("a Fabric 1.20.1 pack asks for a new profile in a Quilt 1.21 profile", asked and asked[0][0] == "Import modpack" and "new profile" in asked[0][1].lower() and "Fabric 1.20.1" in asked[0][1], asked[:1])
pump(1, lambda: len(asked) > 1)
check("then lists the mods and asks to install", len(asked) > 1 and "Alpha Mod" in asked[1][1] and "Survival 2" in asked[1][1], [a[1][:80] for a in asked])
pump(.5); settle()
m2 = M.current_manager()
check("the pack was installed into its own new profile", M.profile_box.get() == "Survival 2" and m2.loader == "fabric" and m2.mc_version == "1.20.1" and {m["id"] for m in m2.store.mods} == {"mr-ALPHA001", "mr-LIBMOD01"}
      and "All 2 mods" in M.status.cget("text"), (M.profile_box.get(), M.status.cget("text")))
# import into a profile that fits: no question about a profile
asked.clear()
M.profile_box.set("Survival"); M.profile_changed(); pump(.3)
mgr = M.current_manager()
for m in list(mgr.store.mods): mgr.remove(m["id"])
M.begin_import(lambda: me.code_to_pack(code)); pump(2, lambda: asked)
check("a pack that fits the open profile goes straight to the question to install", asked and "into the profile Survival" in asked[0][1], asked[:1])
pump(.5); settle()
check("... and is installed there", {m["id"] for m in mgr.store.mods} == {"mr-ALPHA001", "mr-LIBMOD01"})
# a pack with CurseForge mods and no key
asked.clear(); ANSWER[0] = False
cfpack = me.validate_pack({"toolbox_modpack": 1, "kind": "modrinth", "name": "CF", "loader": "fabric", "mc_version": "1.20.1", "mods": [{"source": "curseforge", "project_id": 1, "file_id": 2}]})
M.begin_import(lambda: cfpack); pump(1.5, lambda: asked)
check("a CurseForge pack without a key asks for the key first", asked and asked[0][0] == "CurseForge key needed", asked)
pump(.3)
check("and stops when none is given", "key" in M.status.cget("text").lower() and not M._busy, M.status.cget("text"))
# a pack of another tab / a bad code
M.begin_import(lambda: me.code_to_pack("TBMP1:@@@")); pump(1)
check("a broken code says so", "code" in M.status.cget("text").lower(), M.status.cget("text"))
# copy to a launcher folder
dst = tmp / "launcher"; dst.mkdir()
filedialog.askdirectory = lambda **k: str(dst)
M.copy_to_folder(); pump(.2)
check("Copy mods to... copies the switched-on mods", sorted(p.name for p in dst.iterdir()) == ["alpha-1.1.jar", "lib-2.0.jar"] and "2 mods copied" in M.status.cget("text"), ([p.name for p in dst.iterdir()], M.status.cget("text")))
# the key dialog
from tkinter import simpledialog
simpledialog.askstring = lambda *a, **k: "  KEY-1  "
M.curseforge_key(); pump(.1)
check("the CurseForge key is saved (trimmed)", mc.cf_key() == "KEY-1")
# deleting a profile
ANSWER[0] = False; M.delete_profile(); pump(.2)
check("deleting asks first and 'no' keeps it", (mm.CACHE / "minecraft" / "Survival").is_dir())
ANSWER[0] = True; M.delete_profile(); pump(.4)
check("deleting removes the folder and picks another profile", not (mm.CACHE / "minecraft" / "Survival").exists() and M.profile_box.get() in ("Dialog pack", "Survival 2"), M.profile_box.get())
# the open-folder button
opened = []
mm.open_folder = lambda p: (opened.append(p), True)[1]
M.open_profile(); check("Open mods folder opens the profile's mods folder", opened and opened[0].endswith("mods"), opened)
# the info window of an installed mod
M.nb.select(M.inst_page); pump(.2)
M.profile_box.set("Survival 2"); M.profile_changed(); pump(.4)
M.inst.selection_set(M.inst.get_children()[0]); pump(.1)
M.open_info(M.selected_mod()); pump(1)
check("the info window opens for a Modrinth mod and names its source", any(w.winfo_exists() for w in M.info_wins.values()) and any("Modrinth" in w.source_label() for w in M.info_wins.values()))
for w in list(M.info_wins.values()):
    try: w.destroy()
    except tk.TclError: pass

root.destroy()
print("\nFAILED:" if fails else "\nALL OK", fails or "")
sys.exit(1 if fails else 0)
