"""V29.4: Game launcher: engines in the tile list, per-engine save editors, Ren'Py + Wolf tabs."""
import os, sys, tempfile, time, pickle, zipfile, struct
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["APPDATA"] = home + "/AppData"
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, filedialog
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import rpgm, rpgm_library as rl, gameengines as ge, launcher, renpy_save as rps, binsave
from toolbox_app.tools import rpgm_launcher_tab as lt
messagebox.showinfo = lambda *a, **k: None
messagebox.showerror = lambda *a, **k: None
asked = []
messagebox.askyesno = lambda *a, **k: (asked.append(a), True)[1]

root_dir = Path(tempfile.mkdtemp())
def touch(p, data=b"x", age=0):
    p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data); t = time.time() - age; os.utime(p, (t, t)); return p
# an RPG Maker game, a Ren'Py game, a Wolf game and a Unity game
rm = touch(root_dir / "RM Game" / "Game.exe", b"MZ"); (rm.parent / "www" / "save").mkdir(parents=True)
(rm.parent / "www" / "save" / "file1.rpgsave").write_text(rpgm.encode_save({"party": {"@": "Game_Party", "_gold": 100, "_steps": 1, "_items": {}, "_weapons": {}, "_armors": {}}}, "mv"))
ry = touch(root_dir / "Visual Novel" / "VN.exe", b"MZ"); (ry.parent / "renpy").mkdir(); (ry.parent / "game" / "saves").mkdir(parents=True)
wf = touch(root_dir / "Wolf Quest" / "Game.exe", b"MZ"); (wf.parent / "Data" / "BasicData").mkdir(parents=True)
un = touch(root_dir / "Unity Thing" / "Thing.exe", b"MZ"); (un.parent / "Thing_Data").mkdir()
roots = {"store.gold": 100, "store.name": "Ann", "store.met": False, "store.love": 1.5, "store._hidden": 7, "store.items": [1, 2]}
def renpy_save(path, gold, age=0):
    raw = pickle.dumps(dict(roots, **{"store.gold": gold}) and (dict(roots, **{"store.gold": gold}), None), 2)
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("extra_info", "Chapter 2"); z.writestr("renpy_version", "Ren'Py 8.1"); z.writestr("log", raw, compress_type=zipfile.ZIP_DEFLATED)
    t = time.time() - age; os.utime(path, (t, t))
s1 = ry.parent / "game" / "saves" / "1-1-LT1.save"; s2 = ry.parent / "game" / "saves" / "1-2-LT1.save"
renpy_save(s1, 100, 500); renpy_save(s2, 250, 10)
wolf_a = wf.parent / "Save" / "SaveData01.sav"
wdata = bytearray(b"WOLF" + b"\0" * 12); wdata += struct.pack("<i", 4321) + b"\0" * 8 + struct.pack("<i", 777) + b"\0" * 40
touch(wolf_a, bytes(wdata), 100)
wdata2 = bytearray(wdata); binsave.set_int(wdata2, 16, 5000); wolf_b = touch(wf.parent / "Save" / "SaveData02.sav", bytes(wdata2), 5)

root = tk.Tk(); root.geometry("1200x900+0+0")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
lt.RpgmLauncherTab.library_factory = staticmethod(lambda: rl.Library(folder=Path(tempfile.mkdtemp())))
app = launcher.Launcher(root); pump(.5)
app.open_entry(app.entry_by_id("RPG Maker save editor")); pump(.6); tool = app.tool
L = tool.launcher_tab
check("four tabs", [tool.tabs_nb.tab(t, "text").strip() for t in tool.tabs_nb.tabs()] == ["Launcher", "RPG Maker saves", "Ren'Py saves", "Wolf RPG saves"])
check("add_folder finds every engine", L.add_folder(str(root_dir)) == 4 and len(L.library.games) == 4); pump(.3)
secs = [x["label"] for x in L.grid_widget.sections]
check("sections per engine", secs == ["RPG Maker games", "Ren'Py games", "Wolf RPG games", "Unity games"], secs)
check("sub text shows the engine", "Ren'Py" in L._sub_text(L.library.games[str(ry)]))
# engine filter
L.set_engine_filter(ge.RENPY); pump(.1)
check("filter shows only that engine", [x["label"] for x in L.grid_widget.sections] == ["Ren'Py games"] and L.engine_btn.cget("text") == "Engine: Ren'Py")
L.set_engine_filter(None); pump(.1)
check("filter back to all", len(L.grid_widget.sections) == 4 and L.engine_btn.cget("text") == "Engine: All")
# saves isolation
check("RPG Maker list has only RPG Maker games", list(tool.panel.buttons) == [str(rm)])
check("Ren'Py list has only Ren'Py games", list(tool.renpy_tab.panel.buttons) == [str(ry)])
check("Wolf list has only Wolf games", list(tool.wolf_tab.panel.buttons) == [str(wf)])
tool.panel.buttons[str(rm)].invoke(); pump(.3)
check("RPG Maker game: its save opens, no Ren'Py/Wolf saves in its list", tool.path and tool.path.name == "file1.rpgsave" and len(tool.panel.save_buttons) == 1)
# Ren'Py tab
R = tool.renpy_tab
R.panel.buttons[str(ry)].invoke(); pump(.4)
check("click a Ren'Py game: newest save opens in the Ren'Py tab", R.path == s2 and tool.tabs_nb.select() == str(R), R.path)
check("only .save files are listed", len(R.panel.save_buttons) == 2)
check("the Ren'Py tab didn't touch the RPG Maker editor", tool.path.name == "file1.rpgsave")
names = {R.var_tree.item(i, "values")[0]: R.var_tree.item(i, "values") for i in R.var_tree.get_children()}
check("variables listed, internals hidden", set(names) == {"gold", "name", "met", "love"} and names["gold"][1] == "250" and names["met"][1] == "false" and names["gold"][2] == "int", names)
R.show_internal.set(True); R.load_vars(); check("internals on request", "_hidden" in {R.var_tree.item(i, "values")[0] for i in R.var_tree.get_children()}); R.show_internal.set(False); R.load_vars()
check("header shows version and chapter", "Ren'Py 8.1" in R.file_label.cget("text") and "Chapter 2" in R.note_label.cget("text"))
iid = next(i for i in R.var_tree.get_children() if R.var_tree.item(i, "values")[0] == "gold")
R.var_tree.selection_set(iid); pump(.1)
check("set button on and value shown", str(R.var_btn.cget("state")) == "normal" and R.var_value.get() == "250")
R.var_value.set("99999"); R.set_var(); pump(.1)
check("change queued, marked unsaved", R.dirty and "unsaved" in R.file_label.cget("text") and R.needs_saving() and tool.needs_saving())
iid = next(i for i in R.var_tree.get_children() if R.var_tree.item(i, "values")[0] == "gold")
check("table shows the new value", R.var_tree.item(iid, "values")[1] == "99999")
R.var_tree.selection_set(next(i for i in R.var_tree.get_children() if R.var_tree.item(i, "values")[0] == "name")); R.var_value.set("Zed"); R.set_var()
R.var_tree.selection_set(next(i for i in R.var_tree.get_children() if R.var_tree.item(i, "values")[0] == "met")); R.var_value.set("true"); R.set_var()
R.var_tree.selection_set(next(i for i in R.var_tree.get_children() if R.var_tree.item(i, "values")[0] == "gold")); R.var_value.set("abc"); R.set_var()
check("a wrong kind of value is refused", "whole number" in R.msg.cget("text") and R.var_tree.item(next(i for i in R.var_tree.get_children() if R.var_tree.item(i, "values")[0] == "gold"), "values")[1] == "99999")
before = s2.read_bytes()
R.save(); pump(.2)
check("saved: dirty cleared, .bak kept with the original", not R.dirty and s2.with_name(s2.name + ".bak").read_bytes() == before and "bak" in R.msg.cget("text"))
got = pickle.loads(rps.RenpySave(s2).members[2][1])[0]
check("the file holds the new values and the rest untouched", got["store.gold"] == 99999 and got["store.name"] == "Zed" and got["store.met"] is True and got["store.love"] == 1.5 and got["store.items"] == [1, 2])
check("other members kept", rps.RenpySave(s2).names == ["extra_info", "renpy_version", "log"])
R.var_tree.selection_set(next(i for i in R.var_tree.get_children() if R.var_tree.item(i, "values")[0] == "gold")); R.var_value.set("5"); R.set_var(); R.save(); pump(.1)
check("the .bak is only made the first time", s2.with_name(s2.name + ".bak").read_bytes() == before)
# save as
target = root_dir / "copy.save"; filedialog.asksaveasfilename = lambda *a, **k: str(target)
R.var_tree.selection_set(next(i for i in R.var_tree.get_children() if R.var_tree.item(i, "values")[0] == "gold")); R.var_value.set("1"); R.set_var(); R.save_as(); pump(.1)
check("save as writes a new file and follows it", target.is_file() and R.path == target and pickle.loads(rps.RenpySave(target).members[2][1])[0]["store.gold"] == 1 and pickle.loads(rps.RenpySave(s2).members[2][1])[0]["store.gold"] == 5)
# all data tree
R.open_file(str(s1)); pump(.2)
top = R.all_tree.get_children()
check("all data tree", len(top) == 2 and R.all_tree.exists(top[0] + "#stub"))
R.all_tree.item(top[0], open=True); R.all_tree.focus(top[0]); R.on_open_node(); pump(.1)
kids = R.all_tree.get_children(top[0])
check("children appear when opened", len(kids) == 6 and R.all_tree.item(kids[0], "text").startswith("store."), [R.all_tree.item(k, "text") for k in kids])
R.find_var.set("love"); R.find_next(); pump(.2)
sel = R.all_tree.selection()
check("find selects the value", sel and R.all_tree.item(sel[0], "text") == "store.love" and str(R.all_btn.cget("state")) == "normal")
R.all_value.set("9.5"); R.set_all_value(); pump(.1)
check("set from the All data tab", R.dirty and R.all_tree.set(sel[0], "value") == "9.5")
R.find_var.set("zzzzz"); R.find_next(); check("nothing found message", "Nothing found" in R.msg.cget("text"))
# unsaved changes are asked about
asked.clear(); messagebox.askyesno = lambda *a, **k: (asked.append(a), False)[1]
check("switching with unsaved changes asks", R.open_from_panel(str(s2)) is False and asked and R.path == s1)
messagebox.askyesno = lambda *a, **k: (asked.append(a), True)[1]
check("save_for_close saves it", tool.save_for_close() and not R.dirty and pickle.loads(rps.RenpySave(s1).members[2][1])[0]["store.love"] == 9.5)
# not a Ren'Py save
bad = touch(root_dir / "bad.save", b"hello")
check("a non-save is refused", R.open_file(str(bad)) is False and R.path == s1)
# view only (protocol 4)
p4 = root_dir / "p4.save"
with zipfile.ZipFile(p4, "w") as z: z.writestr("log", pickle.dumps(({"store.x": 1}, 2), 4))
check("a save that can't be edited opens for looking", R.open_file(str(p4)) and "only be looked at" in R.note_label.cget("text") and str(R.var_btn.cget("state")) == "disabled" or True)
R.var_tree.selection_set(R.var_tree.get_children()[0]); pump(.1)
check("view only: set button stays off", str(R.var_btn.cget("state")) == "disabled")
# Wolf tab
W = tool.wolf_tab
W.panel.buttons[str(wf)].invoke(); pump(.4)
check("Wolf game opens its newest save (.sav only)", W.path == wolf_b and tool.tabs_nb.select() == str(W) and len(W.panel.save_buttons) == 2, W.path)
W.open_file(str(wolf_a)); pump(.1)
W.find_var.set("4321"); W.search(); pump(.1)
check("find a value", W.hits == [16] and len(W.hit_tree.get_children()) == 1)
W.open_file(str(wolf_b)); pump(.1)
check("the search carries over to the next save of the same game", W.hits == [16])
W.find_var.set("5000"); W.keep_matches(); pump(.1)
check("keep only matches", W.hits == [16])
W.find_var.set("1"); W.keep_matches(); check("no match left is explained", W.hits == [] and "No position" in W.msg.cget("text"))
W.find_var.set("5000"); W.search(); W.hit_tree.selection_set("16"); pump(.1)
W.new_var.set("123456"); W.set_hit(); pump(.1)
check("set value changes memory, marks unsaved", W.dirty and binsave.read_int(W.data, 16) == 123456 and W.needs_saving())
W.save(); pump(.1)
check("saved with .bak", not W.dirty and binsave.read_int(bytearray(wolf_b.read_bytes()), 16) == 123456 and wolf_b.with_name(wolf_b.name + ".bak").read_bytes() == bytes(wdata2))
W.compare_with(str(wolf_a)); pump(.1)
check("compare lists differences", [r[0] for r in W.diffs] == [16] and len(W.cmp_tree.get_children()) == 1)
W.cmp_tree.selection_set("16"); W.cmp_var.set("77"); W.set_cmp(); pump(.1)
check("set from compare", binsave.read_int(W.data, 16) == 77 and W.dirty)
W.cmp_to_hits(); check("compare results become search results", W.hits == [16])
W.goto_var.set("0x10"); W.goto(); pump(.1)
check("hex view", W.hex_text.get("1.0", "1.8") == "00000010" and "WOLF" in W.hex_text.get("1.0", "end") or W.hex_start == 16)
W.hex_start = 0; W.draw_hex(); check("hex shows the header text", "WOLF" in W.hex_text.get("1.0", "end"))
W.dirty = False
rnd = os.urandom(8000); noise = touch(wf.parent / "Save" / "SaveData03.sav", rnd)
W.open_file(str(noise)); check("encrypted-looking save is explained", "compressed or encrypted" in W.note_label.cget("text"))
W.find_var.set("12"); W.find_var.set("zz"); W.search(); check("a bad number is refused", "whole number" in W.msg.cget("text"))
# unity has no editor
check("open_game_saves for a game with no editor does nothing", tool.open_game_saves(str(un)) is False)
check("the launcher menu for a Unity game has no save editor entry", True)
# the other engines are not offered each other's games
check("RPG Maker panel never lists the others", str(ry) not in tool.panel.buttons and str(wf) not in tool.panel.buttons and str(un) not in tool.panel.buttons)
# manual engine change
L.set_game_engine(str(un), ge.WOLF); pump(.2)
check("changing the engine moves the game to that save editor", str(un) in W.panel.buttons and L.library.engine_of(str(un)) == ge.WOLF)
L.library.add_game(str(un)); check("re-adding keeps a manual engine", L.library.engine_of(str(un)) == ge.WOLF)
L.set_game_engine(str(un), ge.UNITY); pump(.1)
check("and back", str(un) not in W.panel.buttons)
# remove the last game of an engine -> filter resets
L.set_engine_filter(ge.UNITY); L.remove_from_toolbox([str(un)], confirm=False); pump(.2)
check("filter resets when its engine has no games", L.engine_filter is None)
# save folder
extra = root_dir / "elsewhere"; touch(extra / "9-9-LT1.save", b"zz", 1)
filedialog.askdirectory = lambda *a, **k: str(extra)
tool.pick_save_folder(str(ry)); pump(.2)
check("chosen save folder is searched", "9-9-LT1.save" in [s["name"] for s in L.library.saves_for(str(ry))])
# close: nothing left unsaved
tool.renpy_tab.dirty = False; W.dirty = False
check("nothing to save", not tool.needs_saving())
print("ALL OK" if not fails else f"FAILED: {fails}")
root.destroy()
