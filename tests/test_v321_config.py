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
# ---------------- engine
cw = tmp / "CW"; paks = cw / "UNION/Content/Paks"; paks.mkdir(parents=True); (paks / "pakchunk0.pak").write_text("g")
M = me.CrossWorlds(cw, tmp / "data" / "cw.json")
mods = paks / "~mods"
INI = "[Settings]\r\nSpeed=1.5\r\nDebug=false\r\n"
M.install("a", "Mod A", zipf("a.zip", {"ModA/ModA_P.pak": "p", "ModA/ModA_P.utoc": "t", "ModA/ModA_P.ucas": "c", "ModA/config.ini": INI, "ModA/readme.txt": "hi", "ModA/manifest.json": "{}", "ModA/preview.png": "x"}), "1.0")
check("files: the 3 game files; settings file kept; readme / picture / manifest left out", sorted(os.listdir(mods)) == ["ModA_P.pak", "ModA_P.ucas", "ModA_P.utoc", "config.ini"], os.listdir(mods))
check("the store knows the settings file", M.store.get("a").get("configs") == ["config.ini"] and M.config_files("a") == ["config.ini"], M.store.get("a"))
text, how = M.read_config("a", "config.ini")
check("read: line ends normalised, how kept", text == "[Settings]\nSpeed=1.5\nDebug=false\n" and how["crlf"] and not how["bom"] and how["enc"] == "utf-8", (text, how))
M.write_config("a", "config.ini", text.replace("1.5", "3"), how)
check("write: same line ends as before, edit in", (mods / "config.ini").read_bytes() == b"[Settings]\r\nSpeed=3\r\nDebug=false\r\n", (mods / "config.ini").read_bytes())
check("the original is kept at the first change", M.config_original("a", "config.ini") == text)
M.write_config("a", "config.ini", "second\n", how)
check("... and not replaced by later changes", M.config_original("a", "config.ini") == text)
check("no temp file is left behind", not [n for n in os.listdir(mods) if n.startswith(".toolbox-tmp")], os.listdir(mods))
check("a path outside the mod's settings is refused", raises(lambda: M.read_config("a", "../pakchunk0.pak"), "not a settings") and raises(lambda: M.read_config("a", "ModA_P.pak"), "not a settings") and raises(lambda: M.read_config("a", "../../x.ini"), "not a settings"))
check("the original game files are not touched", (paks / "pakchunk0.pak").read_text() == "g")
M.set_enabled("a", False)
check("switched off: the settings stay and are listed", (mods / "config.ini").exists() and M.config_files("a") == ["config.ini"] and not M.installed()[0]["enabled"])
M.set_enabled("a", True)
# an update keeps what the person set
M.install("a", "Mod A", zipf("a2.zip", {"ModA_P.pak": "p2", "ModA_P.utoc": "t", "ModA_P.ucas": "c", "config.ini": "[Settings]\nSpeed=2\nNew=1\n"}), "2.0")
check("update: the person's settings stay", (mods / "config.ini").read_text() == "second\n" and (mods / "ModA_P.pak").read_text() == "p2" and M.store.get("a")["configs"] == ["config.ini"], (mods / "config.ini").read_text())
check("update: the new default is what Restore original brings back", M.config_original("a", "config.ini") == "[Settings]\nSpeed=2\nNew=1\n", M.config_original("a", "config.ini"))
# a name that is taken
M.install("b", "Mod B", zipf("b.zip", {"ModB_P.pak": "p", "config.ini": "[B]\n", "ModB_P.json": '{"x": 1}'}), "1.0")
check("a settings file with a taken name is not copied over the other mod's", (mods / "config.ini").read_text() == "second\n" and (mods / "ModB_P.json").exists(), os.listdir(mods))
check("... and the note says so", "config.ini" in (M.store.get("b").get("note") or ""), M.store.get("b"))
check("Mod B has its own settings file only", M.config_files("b") == ["ModB_P.json"], M.config_files("b"))
check("Mod A did not get Mod B's file", M.config_files("a") == ["config.ini"])
M.install("c", "Mod C", zipf("c.zip", {"ModC_P.pak": "p"}), "1.0")
check("a mod without settings lists none", M.config_files("c") == [] and M.store.get("c").get("configs") is None)
# found mods: folder and loose
ff = tmp / "CW2"; p2 = ff / "UNION/Content/Paks"; (p2 / "~mods/Folk").mkdir(parents=True); (p2 / "pakchunk0.pak").write_text("g")
for n, c in (("~mods/Folk/Folk.pak", "p"), ("~mods/Folk/options/settings.json", "{}"), ("~mods/Folk/readme.txt", "r"), ("~mods/Loose_P.pak", "p"), ("~mods/Loose_P.ini", "[a]"), ("~mods/Loose_P2.ini", "[b]"),
             ("~mods/Loose_P_settings.json", "{}"), ("~mods/Other.ini", "[c]"), ("~mods/Other_P.pak", "p")):
    (p2 / n).parent.mkdir(parents=True, exist_ok=True); (p2 / n).write_text(c)
F = me.CrossWorlds(ff, tmp / "data" / "cw2.json"); F.adopt_existing()
ids = {m["name"].split(" ")[0]: m["id"] for m in F.store.mods}
check("found folder mod: settings anywhere inside its folder (not the readme)", F.config_files(ids["Folk"]) == ["Folk/options/settings.json"], F.config_files(ids["Folk"]))
check("found loose mod: settings called like its .pak (plus _settings), not Loose_P2 or Other", F.config_files(ids["Loose_P"]) == ["Loose_P.ini", "Loose_P_settings.json"], F.config_files(ids["Loose_P"]))
check("a mod called Other_P is not given Other.ini", F.config_files(ids["Other_P"]) == [])
# encodings
(mods / "ModB_P.json").write_bytes(b"\xef\xbb\xbf{\"x\": \"\xc3\xa9\"}\n")
t, h = M.read_config("b", "ModB_P.json")
check("utf-8 with BOM: read and written back with the BOM", t == '{"x": "é"}\n' and h["bom"], (t, h))
M.write_config("b", "ModB_P.json", t.replace("é", "è"), h)
check("... byte for byte", (mods / "ModB_P.json").read_bytes() == b"\xef\xbb\xbf{\"x\": \"\xc3\xa8\"}\n", (mods / "ModB_P.json").read_bytes())
(mods / "ModB_P.json").write_bytes(b'{"x": "caf\xe9"}\n')
t, h = M.read_config("b", "ModB_P.json")
M.write_config("b", "ModB_P.json", t, h)
check("an old code page file is read and written back unchanged", h["enc"] == "latin-1" and (mods / "ModB_P.json").read_bytes() == b'{"x": "caf\xe9"}\n', (t, h))
(mods / "ModB_P.json").write_bytes("{\"u\": 1}\r\n".encode("utf-16"))
t, h = M.read_config("b", "ModB_P.json")
M.write_config("b", "ModB_P.json", t, h)
check("utf-16 is kept", h["enc"] == "utf-16" and (mods / "ModB_P.json").read_bytes() == "{\"u\": 1}\r\n".encode("utf-16"), (t, h))
(mods / "ModB_P.json").write_bytes(b"\x00\x01\x02binary")
check("a binary file is refused", raises(lambda: M.read_config("b", "ModB_P.json"), "not a text"))
(mods / "ModB_P.json").write_bytes(b"x" * (me.CONFIG_MAX + 1))
check("a huge file is refused", raises(lambda: M.read_config("b", "ModB_P.json"), "too big"))
(mods / "ModB_P.json").write_text("{}")
check("is_config_file", me.is_config_file("a/b.ini") and me.is_config_file("x.JSON") and me.is_config_file("my_settings.txt") and not me.is_config_file("readme.txt") and not me.is_config_file("manifest.json") and not me.is_config_file("a.ini.disabled") and not me.is_config_file("a.pak") and not me.is_config_file(".toolbox-tmp-a.ini"))
# remove deletes the settings and the kept originals
orig_dir = M._originals("a")
check("the original of A is kept on disk before removing", orig_dir.is_dir())
M.remove("a")
check("remove: settings and kept originals are gone", not (mods / "config.ini").exists() and not orig_dir.exists() and not (mods / "ModA_P.pak").exists())
# ---------------- UI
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
Ctab.set_path(gm); pump(.3)
mgr = Ctab.current_manager()
mgr.install("a", "Mod A", zipf("ua.zip", {"A_P.pak": "p", "config.ini": "[S]\nSpeed=1\n"}), "1.0")
mgr.install("c", "Mod C", zipf("uc.zip", {"C_P.pak": "p"}), "1.0")
mgr.install("j", "Mod J", zipf("uj.zip", {"J_P.pak": "p", "J_P.json": '{"a": 1}', "J_P_options.ini": "[o]\nx=1\n"}), "1.0")
Ctab.refresh_installed(); pump(.2)
vals = {Ctab.inst.item(i)["values"][0]: Ctab.inst.item(i)["values"] for i in Ctab.inst.get_children()}
check("the gear column is shown for CrossWorlds", len(Ctab.inst.cget("displaycolumns")) == 5)
check("a gear sits next to each mod that has settings, and only those", vals["Mod A"][3] == "⚙" and vals["Mod J"][3] == "⚙" and vals["Mod C"][3] == "", vals)
def rowof(i): return str([str(m["id"]) for m in Ctab.inst_ids].index(i))
class Ev:
    def __init__(s, x, y): s.x, s.y = x, y
def click_gear(i, real=False):
    Ctab.update_idletasks(); Ctab.inst.update()
    Ctab.inst.see(rowof(i)); root.update()
    x0, y0, w, h = Ctab.inst.bbox(rowof(i), "cfg")
    x, y = x0 + w // 2, y0 + h // 2
    if real:                                    # a real (synthetic) mouse click on the list
        Ctab.inst.event_generate("<Motion>", x=x, y=y)
        Ctab.inst.event_generate("<ButtonPress-1>", x=x, y=y)
        Ctab.inst.event_generate("<ButtonRelease-1>", x=x, y=y)
    else:                                       # (Tk drops synthetic clicks once other windows had the focus: the handler is called as Tk would)
        Ctab.inst_click(Ev(x, y))
    pump(.3)
tool.tabs.select(Ctab); Ctab.nb.select(Ctab.inst_page); pump(.4)
click_gear("c")
check("clicking where there is no gear opens nothing", not Ctab.cfg_wins)
click_gear("a", real=True)
W = Ctab.cfg_wins.get("a")
check("clicking the gear opens the settings window of that mod", W is not None and W.winfo_exists() and "Mod A" in W.title(), Ctab.cfg_wins)
check("it shows the file", W is not None and W.current_text() == "[S]\nSpeed=1\n" and W.cur == "config.ini" and not W.dirty(), W and W.current_text())
check("one file: no file picker", W is not None and not W.file_box.winfo_ismapped() and "config.ini" in W.file_label.cget("text"))
check("nothing changed: Save is off", str(W.save_btn.cget("state")) == "disabled")
click_gear("a")
check("a second click brings the same window, no second one", Ctab.cfg_wins.get("a") is W and len(Ctab.cfg_wins) == 1)
W.text.insert("end", "Extra=1\n"); pump(.2)
check("typing: unsaved shows and Save turns on", W.dirty() and "Unsaved" in W.state_label.cget("text") and str(W.save_btn.cget("state")) == "normal", W.state_label.cget("text"))
W.save(); pump(.2)
check("Save writes the file in the mod folder", (gp / "~mods" / "config.ini").read_text() == "[S]\nSpeed=1\nExtra=1\n" and not W.dirty(), (gp / "~mods" / "config.ini").read_text())
check("... and says so, in the window and the tab", "Saved config.ini" in W.msg.cget("text") and "Saved the settings of Mod A" in Ctab.status.cget("text"))
W.text.insert("1.0", "Oops\n"); pump(.1)
W.reload(); pump(.1)
check("Undo changes shows the saved text again", W.current_text() == "[S]\nSpeed=1\nExtra=1\n" and not W.dirty())
check("Restore original is on after a save and brings the first text back", str(W.orig_btn.cget("state")) == "normal")
W.restore_original(); pump(.1)
check("... the original text is shown (not yet saved)", W.current_text() == "[S]\nSpeed=1\n" and W.dirty())
W.reload(); pump(.1)
# close with unsaved changes
answers = []
mm.messagebox.askyesnocancel = lambda *a, **k: answers.pop(0)
W.text.insert("end", "Late=1\n"); pump(.1)
answers[:] = [None]; W.close(); pump(.1)
check("Close with unsaved changes asks; Cancel keeps the window", W.winfo_exists() and W.dirty())
answers[:] = [False]; W.close(); pump(.2)
check("Close, don't save: window gone, file as it was", not W.winfo_exists() and "Late" not in (gp / "~mods" / "config.ini").read_text() and not Ctab.cfg_wins)
# two settings files, JSON check
click_gear("j"); W = Ctab.cfg_wins["j"]
check("two files: a picker lists both", W.file_box.winfo_ismapped() and list(W.file_box.cget("values")) == ["J_P.json", "J_P_options.ini"], W.file_box.cget("values"))
W.text.delete("1.0", "end"); W.text.insert("1.0", '{"a": 1,}'); pump(.1)
asked = []
mm.messagebox.askyesno = lambda *a, **k: (asked.append(a), False)[1]
W.save(); pump(.1)
check("invalid JSON: asked first, 'no' leaves the file alone", asked and "valid JSON" in asked[0][1] and (gp / "~mods" / "J_P.json").read_text() == '{"a": 1}' and W.dirty(), asked)
mm.messagebox.askyesno = lambda *a, **k: True
W.save(); pump(.1)
check("... 'yes' saves it anyway and the window notes the problem", (gp / "~mods" / "J_P.json").read_text() == '{"a": 1,}' and "Note" in W.msg.cget("text"), W.msg.cget("text"))
W.text.delete("1.0", "end"); W.text.insert("1.0", '{"a": 2}'); pump(.1)
answers[:] = [True]
W.file_box.set("J_P_options.ini"); W.pick_file(); pump(.2)
check("switching files with changes asks and saves when told to", W.cur == "J_P_options.ini" and (gp / "~mods" / "J_P.json").read_text() == '{"a": 2}' and W.current_text() == "[o]\nx=1\n", (W.cur, (gp / "~mods" / "J_P.json").read_text()))
W.text.insert("end", "y=2\n"); pump(.1)
answers[:] = [None]
W.file_box.set("J_P.json"); W.pick_file(); pump(.1)
check("Cancel when switching: stays on the file, with its text", W.cur == "J_P_options.ini" and W.file_box.get() == "J_P_options.ini" and W.dirty())
W.save(); W.close(); pump(.1)
# the toolbar button and the info window
Ctab.inst.selection_set(rowof("a")); Ctab.inst_pick(); pump(.1)
check("the toolbar button is on for a mod with settings", str(Ctab.config_btn.cget("state")) == "normal")
Ctab.inst.selection_set(rowof("c")); Ctab.inst_pick(); pump(.1)
check("... and off for one without", str(Ctab.config_btn.cget("state")) == "disabled")
Ctab.inst.selection_set(rowof("a")); Ctab.inst_pick(); Ctab.configure_selected(); pump(.3)
check("the toolbar button opens the window", "a" in Ctab.cfg_wins and Ctab.cfg_wins["a"].winfo_exists())
Ctab.cfg_wins["a"].close(); pump(.1)
Ctab.open_info(Ctab.inst_ids[int(rowof("a"))]); pump(.4)
iw = list(Ctab.info_wins.values())[-1]
check("the info window has the button, on", str(iw.config_btn.cget("state")) == "normal")
iw.config_btn.invoke(); pump(.3)
check("... and it opens the settings", "a" in Ctab.cfg_wins and Ctab.cfg_wins["a"].winfo_exists())
Ctab.cfg_wins["a"].close(); iw.close(); pump(.1)
Ctab.open_info(Ctab.inst_ids[int(rowof("c"))]); pump(.4)
iw = list(Ctab.info_wins.values())[-1]
check("the info window of a mod without settings: button off", str(iw.config_btn.cget("state")) == "disabled")
iw.close()
# double-click on the gear does not open the info window, on a name does
n_info = len(Ctab.info_wins)
x0, y0, w, h = Ctab.inst.bbox(rowof("c"), "name")
Ctab.inst_double(Ev(x0 + 5, y0 + h // 2)); pump(.3)
check("double-click on a name still opens the info window", len(Ctab.info_wins) == n_info + 1)
for wi in list(Ctab.info_wins.values()): wi.close()
gx, gy, gw, gh = Ctab.inst.bbox(rowof("a"), "cfg")
Ctab.inst_double(Ev(gx + gw // 2, gy + gh // 2)); pump(.2)
check("double-click on a gear does not open the info window too", len(Ctab.info_wins) == 0, len(Ctab.info_wins))
# a mod removed while its window is open
click_gear("j"); W = Ctab.cfg_wins["j"]
mgr.remove("j"); Ctab.refresh_installed(); pump(.1)
check("a removed mod has no gear any more", [m["id"] for m in Ctab.inst_ids] == ["a", "c"] or sorted(m["id"] for m in Ctab.inst_ids) == ["a", "c"])
W.close(); pump(.1)
# other tabs: no gear column
D.set_path(tmp); pump(.2)
check("Deadlock / Thunderstore: no gear column", len(D.inst.cget("displaycolumns")) == 4 and len(R.inst.cget("displaycolumns")) == 4, (D.inst.cget("displaycolumns"), R.inst.cget("displaycolumns")))
print("FAILS:", fails or "none")
root.destroy()
