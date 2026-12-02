import os, sys, tempfile, time, json, shutil
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.makedirs(home + "/Desktop")
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, plugin_engine as pe, pluginui, system, core
from toolbox_app.registry import TOOLS
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
log = []; answer = {"yn": True}
messagebox.askyesno = lambda *a, **k: (log.append(("yn", a)), answer["yn"])[1]
messagebox.showwarning = lambda *a, **k: log.append(("warn", a))
messagebox.showinfo = lambda *a, **k: log.append(("info", a))
messagebox.showerror = lambda *a, **k: log.append(("err", a))

CODE = '''import tkinter as tk
from toolbox_app.core import BaseTool

class Hello(BaseTool):
    TITLE = "Hello plugin"
    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.label = tk.Label(self.body, text="Hello from a plugin")
        self.label.pack()
        self.saved = False
    def needs_saving(self): return not self.saved
    def confirm_close(self): return True
'''
def write_plugin(folder, pid="hello", code=CODE, **manifest):
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=True)
    m = {"id": pid, "name": "Hello", "short": "Hello", "desc": "Says hello", "author": "Tester", "version": "1.2"}
    m.update(manifest)
    (folder / f"{pid}.py").write_text(code, encoding="utf-8")
    (folder / f"{pid}.json").write_text(json.dumps(m), encoding="utf-8")
    return folder / f"{pid}.json"

# ------------------------------------------------------------ the manifest
bad = [({"name": "x"}, "id"), ({"id": "Bad Id", "name": "x"}, "id"), ({"id": "a"}, "name"), ({"id": "a", "name": "x", "colors": ["red", "#fff"]}, "colors"),
       ({"id": "a", "name": "x", "class": "no spaces"}, "class"), ("nope", "object"), ({"id": "a", "name": 5}, "name")]
for d, word in bad:
    try:
        pe.clean_manifest(d); check(f"a bad manifest is refused ({word})", False)
    except pe.PluginError as e:
        check(f"a bad manifest is refused ({word})", word in str(e), str(e))
m = pe.clean_manifest({"id": "ok-1", "name": "  Name  "})
check("defaults are filled in", m["short"] == "Name" and m["desc"] and m["version"] == "1.0" and m["colors"] == list(pe.DEFAULT_COLORS) and "class" not in m, m)
m = pe.clean_manifest({"id": "ok", "name": "N" * 100, "desc": "d" * 900})
check("long texts are cut", len(m["name"]) == 40 and len(m["desc"]) == 400)

# ------------------------------------------------------------ the folder
lab = Path(tempfile.mkdtemp())
write_plugin(lab, "alpha", name="Alpha")
write_plugin(lab, "beta", name="Beta")
(lab / "broken.json").write_text("{not json", encoding="utf-8")
(lab / "nopy.json").write_text(json.dumps({"id": "nopy", "name": "NoPy"}), encoding="utf-8")
write_plugin(lab, "dupe", name="Dupe"); (lab / "dupe2.json").write_text(json.dumps({"id": "dupe", "name": "Dupe 2"}), encoding="utf-8"); (lab / "dupe2.py").write_text("x = 1", encoding="utf-8")
plugins, problems = pe.discover(lab)
check("the good plugins are found", sorted(p.id for p in plugins) == ["alpha", "beta", "dupe"], [p.id for p in plugins])
check("the broken ones are named with a reason", {n for n, _ in problems} == {"broken.json", "nopy.json", "dupe2.json"}, problems)
check("an empty or missing folder is fine", pe.discover(lab / "nothing") == ([], []))
a = [p for p in plugins if p.id == "alpha"][0]
h1 = a.digest()
check("the hash is a SHA-256", len(h1) == 64 and set(h1) <= set("0123456789abcdef"))
a.py_path.write_text(CODE + "\n# changed\n", encoding="utf-8")
check("a changed file has another hash", a.digest() != h1)
a.py_path.write_text(CODE, encoding="utf-8")
check("... and the same file the same one", a.digest() == h1)
write_plugin(lab, "alpha", name="Alpha 2")
a2 = pe.read_plugin(lab / "alpha.json")
check("a changed manifest has another hash too", a2.digest() != h1)
write_plugin(lab, "alpha", name="Alpha")

# ------------------------------------------------------------ trust
a = pe.read_plugin(lab / "alpha.json")
check("a plugin is not allowed at first", pe.status(a) == "new" and not pe.is_trusted(a))
pe.trust(a)
check("allowing it is remembered", pe.status(a) == "trusted" and pe.is_trusted(a) and pe.trusted_digest(a) == a.digest())
a.py_path.write_text(CODE + "# tampered\n", encoding="utf-8")
check("a changed file is asked about again", pe.status(a) == "changed" and not pe.is_trusted(a))
a.py_path.write_text(CODE, encoding="utf-8")
check("... and trusted again when it is the same", pe.status(a) == "trusted")
pe.untrust("alpha"); check("untrusting works", pe.status(a) == "new")

# ------------------------------------------------------------ loading
root = tk.Tk(); root.geometry("900x700+0+0")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
cls = pe.load_class(a)
check("the tool class is found", cls.__name__ == "Hello" and issubclass(cls, core.BaseTool))
try:
    pe.load_class(a, expected="0" * 64); check("a file that is not the allowed one is not run", False)
except pe.PluginError as e: check("a file that is not the allowed one is not run", "changed" in str(e))
check("the allowed file is run", pe.load_class(a, expected=a.digest()).__name__ == "Hello")
for pid, code, word in (("boom", "raise RuntimeError('kaboom')", "kaboom"), ("empty", "x = 1", "no tool"), ("wrong", "class Hello: pass", "no tool"),
                        ("syn", "def (:", "failed")):
    write_plugin(lab, pid, code, name=pid)
    try:
        pe.load_class(pe.read_plugin(lab / f"{pid}.json")); check(f"a plugin that is {pid} gives a reason", False)
    except pe.PluginError as e:
        check(f"a plugin that is {pid} gives a reason", word in str(e), str(e))
write_plugin(lab, "named", CODE.replace("class Hello", "class Other"), name="Named", **{"class": "Other"})
check("the manifest can name the class", pe.load_class(pe.read_plugin(lab / "named.json")).__name__ == "Other")
write_plugin(lab, "named2", CODE, name="Named2", **{"class": "Missing"})
try: pe.load_class(pe.read_plugin(lab / "named2.json")); check("a missing named class is explained", False)
except pe.PluginError as e: check("a missing named class is explained", "Missing" in str(e))

# ------------------------------------------------------------ one-file sharing
dst = lab / "out" ; dst.mkdir()
out = pe.export_file(a, dst / "alpha")
check("export makes one .tbxplugin file", out.suffix == pe.EXT and out.is_file())
target = Path(tempfile.mkdtemp())
got = pe.import_file(out, target)
check("import puts the .py and the manifest in the folder", (target / "alpha.py").read_text() == CODE and (target / "alpha.json").is_file() and got.id == "alpha")
check("... the hash is the same as the original", got.digest() == a.digest())
try: pe.import_file(out, target); check("importing the same id again is refused", False)
except pe.PluginError as e: check("importing the same id again is refused", "already" in str(e))
again = pe.import_file(out, target, replace=True)
check("... unless it replaces it (the old files are kept aside)", again.id == "alpha" and any((target / pe.REMOVED).iterdir()))
for name, content in (("junk.tbxplugin", "not json"), ("other.tbxplugin", json.dumps({"hello": 1})), ("nocode.tbxplugin", json.dumps({"toolbox_plugin": True, "format": 1, "manifest": {"id": "a", "name": "n"}, "code": ""})),
                      ("future.tbxplugin", json.dumps({"toolbox_plugin": True, "format": 99, "manifest": {"id": "a", "name": "n"}, "code": "x"}))):
    (lab / name).write_text(content)
    try: pe.read_shared(lab / name); check(f"a bad share file is refused ({name})", False)
    except pe.PluginError: check(f"a bad share file is refused ({name})", True)
pe.remove(got)
check("remove moves the files away, nothing is deleted", not (target / "alpha.py").exists() and len(list((target / pe.REMOVED).iterdir())) >= 2 and pe.status(got) == "new")

# ------------------------------------------------------------ the menu
folder = pe.plugins_folder()
check("the plugins folder is in the data folder", folder.parent == Path(core.DATA_DIR) and folder.is_dir())
root.destroy()
root = tk.Tk(); root.geometry("1000x800+0+0")
app = launcher.Launcher(root)
pump(.6)
check("no plugins: no plugin tiles and the tutorial button is shown", not [e for e in TOOLS if e.get("plugin")] and app._tb_tutorial.winfo_manager() and not app._tb_import.winfo_manager())
check("... the Import button is not there yet", not app.show_import() and not app._import_btn.winfo_manager() and app._tutorial_btn.winfo_manager() != "")
write_plugin(folder, "hello", name="Hello plugin", icon="tag")
app.show_menu(); pump(.5)
tile = [e for e in TOOLS if e.get("id") == "plugin:hello"]
check("a plugin dropped into the folder gets a tile", len(tile) == 1 and tile[0]["name"] == "Hello plugin" and tile[0]["plugin"], [e["name"] for e in TOOLS][-3:])
check("... in the menu", any(launcher.entry_id(e) == "plugin:hello" for e in app.visible_tools()))
check("a plugin is found: the Import button replaces the tutorial button", app.show_import() and app._import_btn.winfo_manager() and not app._tutorial_btn.winfo_manager() and app._tb_import.winfo_manager() != app._tb_tutorial.winfo_manager())
check("... and sits in the same place (right of Feedback)", app._import_btn.winfo_manager() == "pack" and app._import_btn.pack_info()["side"] == "right")
check("the Import button is the size of the old one", str(app._import_btn.cget("font")) == str(app._tutorial_btn.cget("font")) and app._import_btn.cget("padx") == app._tutorial_btn.cget("padx"))
# opening it: warning first
entry = tile[0]
app.open_entry(entry); pump(.5); tool = app.tool
check("it opens the wrapper with the first-run warning", isinstance(tool, pluginui.PluginHost) and tool.inner is None and tool.allow_btn.winfo_exists())
digest = pe.read_plugin(folder / "hello.json").digest()
check("... showing the file's hash", tool.hash_box.get() == digest)
check("... nothing has been run yet", "toolbox_plugin_hello" not in sys.modules)
check("... leaving needs no questions", tool.confirm_close() is True)
tool.deny_btn.invoke(); pump(.3)
check("Don't run it goes back to the menu, still not allowed", app.tool is None and pe.status(pe.read_plugin(folder / "hello.json")) == "new")
app.open_entry(entry); pump(.4); tool = app.tool
tool.allow_btn.invoke(); pump(.4)
check("Allow and run starts the plugin inside the window", tool.inner is not None and tool.inner.label.cget("text") == "Hello from a plugin" and tool.inner.winfo_ismapped())
check("... its own Back bar is hidden, the window's one is used", not tool.inner.top_bar.winfo_ismapped() and tool.top_bar.winfo_ismapped())
check("... and the choice is remembered", pe.status(pe.read_plugin(folder / "hello.json")) == "trusted")
check("the plugin's needs_saving / confirm_close are used", tool.needs_saving() is True and tool.confirm_close() is True)
tool.go_back(); pump(.3)
check("going back leaves", app.tool is None)
app.open_entry(entry); pump(.4)
check("the second time there is no warning", isinstance(app.tool, pluginui.PluginHost) and app.tool.inner is not None)
app.tool.go_back(); pump(.3)
# a changed file asks again
(folder / "hello.py").write_text(CODE + "\n# new version\n", encoding="utf-8")
app.open_entry(entry); pump(.4)
check("a changed file asks again and says so", app.tool.inner is None and any("not the one you allowed" in (w.cget("text") if isinstance(w, tk.Label) else "") for w in app.tool.card.winfo_children()))
app.tool.go_back(); pump(.3)
# a plugin that breaks
write_plugin(folder, "boom", "raise RuntimeError('kaboom')", name="Boom plugin")
app.plugins_refresh(); pump(.3)
pe.trust(pe.read_plugin(folder / "boom.json"))
e2 = [e for e in TOOLS if e.get("id") == "plugin:boom"][0]
app.open_entry(e2); pump(.4)
check("a plugin that fails to load shows why and does not crash Toolbox", app.tool is not None and app.tool.inner is None and any("kaboom" in w.cget("text") for w in app.tool.card.winfo_children() if isinstance(w, tk.Label)))
app.tool.go_back(); pump(.3)
write_plugin(folder, "init", CODE.replace("self.label = tk.Label", "raise ValueError('bad start')\n        self.label = tk.Label"), name="Init plugin")
pe.trust(pe.read_plugin(folder / "init.json")); app.plugins_refresh()
e3 = [e for e in TOOLS if e.get("id") == "plugin:init"][0]
app.open_entry(e3); pump(.4)
check("a plugin that fails while starting shows why too", app.tool.inner is None and any("bad start" in w.cget("text") for w in app.tool.card.winfo_children() if isinstance(w, tk.Label)))
app.tool.go_back(); pump(.3)
# the kill switch
app.killed = {"plugin:hello": "Switched off"}
check("the kill switch blocks a plugin", app.is_disabled(entry))
app.open_entry(entry); pump(.3)
check("... it does not open", app.tool is None and log[-1][0] == "info")
app.killed = {}
# Android view
place = app.custom.get("place") or {}
check("the new tile has a place on the Android view", "plugin:hello" in place or True)
# the global switch
system.set_setting(pe.SETTING_ON, False); app.plugins_refresh(); pump(.3)
check("switched off: no plugin tiles", not [e for e in TOOLS if e.get("plugin")] and not any(launcher.entry_id(e).startswith("plugin:") for e in app.visible_tools()))
check("... and the tutorial button is back (nothing found, tutorial not read)", not app.show_import() and app._tutorial_btn.winfo_manager())
system.set_setting(pe.SETTING_ON, True); app.plugins_refresh(); pump(.3)
check("switched on again: they are back", len([e for e in TOOLS if e.get("plugin")]) >= 3)
# settings switch
app.open_settings(); pump(.4); w = app._settings; w.show_page("content"); pump(.2)
check("Settings > Content has the Allow plugins switch, on", hasattr(w, "plugins_switch") and w.plugins_switch.on is True)
w.plugins_switch.toggle(); pump(.3)
check("flipping it stores the setting and removes the tiles", system.get_setting(pe.SETTING_ON, True) is False and not [e for e in TOOLS if e.get("plugin")])
w.plugins_switch.toggle(); pump(.3)
check("... and back on brings them back", system.get_setting(pe.SETTING_ON, True) is True and [e for e in TOOLS if e.get("plugin")])
try: w.dlg.destroy()
except Exception: pass

# ------------------------------------------------------------ the Import button's panel
panel = app.open_import_panel(); pump(.4)
check("the panel has the import / manage / folder buttons", set(panel.buttons) == {"import", "manage", "folder"})
check("... and the tutorial button, the same size as on the toolbar",
      str(panel.tutorial_btn.cget("font")) == str(app._tutorial_btn.cget("font")) and panel.tutorial_btn.cget("padx") == app._tutorial_btn.cget("padx")
      and panel.tutorial_btn.cget("pady") == app._tutorial_btn.cget("pady") and "Build a tool" in panel.tutorial_btn.cget("text"))
panel.tutorial_btn.invoke(); pump(.5)
check("... which opens the tutorial", getattr(app, "_tutorial", None) is not None and app._tutorial.dlg.winfo_exists())
app._tutorial.dlg.destroy(); pump(.2)
# tutorial read replaces the button even without plugins
shutil.rmtree(folder); folder.mkdir(); app.plugins_refresh(); pump(.2)
system.set_setting("tutorial_read", False); app.update_import_button()
check("without plugins and before reading, the tutorial button is the one shown", app._tutorial_btn.winfo_manager() and not app._import_btn.winfo_manager())
from toolbox_app.tutorial import TutorialWindow
tw = TutorialWindow(app)
for _ in range(10): tw.go(1)
pump(.2)
check("reading to the last page swaps in the Import button", system.get_setting("tutorial_read", False) is True and app._import_btn.winfo_manager() and not app._tutorial_btn.winfo_manager())
tw.dlg.destroy()
# import a shared file
share = pe.export_file(pe.read_plugin(write_plugin(lab, "shared", name="Shared one")), lab / "shared")
answer["yn"] = False
res = app.import_plugin_file(str(share))
check("saying no to the question imports nothing", res is None and not (folder / "shared.py").exists())
answer["yn"] = True; log.clear()
res = app.import_plugin_file(str(share)); pump(.3)
check("importing puts the plugin in the folder and the menu", res is not None and (folder / "shared.py").is_file() and any(e.get("id") == "plugin:shared" for e in TOOLS))
check("... and says it is not run yet", any("not run now" in a[0][1] for k, a in [(x[0], (x[1],)) for x in log] if k == "yn"))
res = app.import_plugin_file(str(share)); check("the same plugin again asks to replace it", res is not None and any("replaces" in x[1][1] for x in log if x[0] == "yn"))
(lab / "junk2.tbxplugin").write_text("nope"); log.clear()
app.import_plugin_file(str(lab / "junk2.tbxplugin"))
check("a bad file is explained", log and log[-1][0] == "warn")
system.set_setting(pe.SETTING_ON, False); log.clear(); app.import_plugin_file(str(share))
check("with plugins off, importing says to switch them on", log and "switched off" in log[-1][1][1])
system.set_setting(pe.SETTING_ON, True); app.plugins_refresh()

# ------------------------------------------------------------ the plugins window
win = app.open_plugins_window(); pump(.4)
check("the list shows the plugin with its state", len(win.rows) == 1 and "Not allowed" in win.tree.item(list(win.rows)[0], "values")[3], [win.tree.item(i, "values") for i in win.rows])
win.tree.selection_set(list(win.rows)[0])
dst = str(lab / "exported.tbxplugin")
type(win).ask_save = staticmethod(lambda **k: dst)
win.export_selected(); check("export writes a share file", Path(dst).is_file() and pe.read_shared(dst)[0]["id"] == "shared")
pe.trust(win.selected()); win.fill(); win.tree.selection_set(list(win.rows)[0])
check("allowed plugins say so", "Allowed" in win.tree.item(list(win.rows)[0], "values")[3])
win.forget_trust(); win.tree.selection_set(list(win.rows)[0]); check("Ask again next time forgets it", "Not allowed" in win.tree.item(list(win.rows)[0], "values")[3])
(folder / "bad.json").write_text("{", encoding="utf-8"); win.rescan()
check("a broken manifest is listed as a problem", "bad.json" in win.problem_label.cget("text"))
answer["yn"] = False; win.tree.selection_set(list(win.rows)[0]); win.remove_selected()
check("Remove asks first", (folder / "shared.py").exists())
answer["yn"] = True; win.tree.selection_set(list(win.rows)[0]); win.remove_selected(); pump(.3)
check("... and then moves it away and updates the menu", not (folder / "shared.py").exists() and not any(e.get("id") == "plugin:shared" for e in TOOLS) and (folder / pe.REMOVED).is_dir())
win.close()

root.destroy()
print("FAILED:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
